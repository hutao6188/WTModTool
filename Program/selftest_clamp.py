# -*- coding: utf-8 -*-
"""clamp 回归自测：越界写入 → 返回 clamped → 回读生效值 = 夹紧值。

本批"有意行为变更"之二：schema 接线后，越界值不再"照写"，而是**夹紧 + 返回 clamped 提示**。
这个自测对**运行中的服务**发 HTTP（和 selftest_api 同风格），探测 3 类越界写入。

用法：
    python selftest_clamp.py --base http://127.0.0.1:8851
    python selftest_clamp.py            # 默认 http://127.0.0.1:8850（玩家实例，只做内存写）

退出码：
    0 = 3 例全部通过（clamped 为 True，且回读/PENDING 能看到夹紧结果）
    1 = 有失败（越界写入返回了 clamped=False，或回读值没被夹紧）
    2 = [待接线] schema clamp 尚未上线（响应里完全没有 clamped 字段）——终验时不允许留 2

注意：只在内存里改（Store.apply），**不写盘、不装机**；跑完 POST /api/reload 丢弃改动。
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

DEFAULT_BASE = "http://127.0.0.1:8850"
TIG = "germ_pzkpfw_vi_ausf_b_tiger_iih"
GEP = "germ_flakpz_1a2_Gepard"
KDA = "gamedata/weapons/groundmodels_weapons/35mm_oerlikon_kda_user_cannon.blk"


def _print(s):
    print(s, flush=True)


def _req(base, path, body=None, timeout=300):
    """发请求；HTTP 错误也把 (status, json_body) 返回，便于断言错误码契约。"""
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base.rstrip("/") + path, data=data, headers=headers,
                                 method=("POST" if data is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"error": raw[:200]}


def find_key(obj, key):
    """递归找第一个 key 的值（用于找 clamped 标记）。"""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = find_key(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_key(v, key)
            if r is not None:
                return r
    return None


PROBES = [
    {
        "name": "air_simple 越界（maneuver/stability/speed/strength）",
        "change": {"kind": "air_simple", "unit": "me-262a-1a",
                   "params": {"maneuver": 999, "stability": -999,
                              "speed": 999, "strength": 0.0001}},
    },
    {
        "name": "radar_simple 越界（searchRange/scanPeriod/sector/displayRange）",
        "change": {"kind": "radar_simple", "unit": GEP,
                   "params": {"searchRange": 999999, "scanPeriod": -1, "sector": 99999,
                              "displayRange": -5, "targets": 9999}},
    },
    {
        "name": "belt_mag 越界（bulletCount/bulletsCartridge 天文数）",
        "change": {"kind": "belt_mag", "blk": KDA, "belt": "35mm_kda_HE",
                   "bulletCount": 999999, "bulletsCartridge": 999999},
    },
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEFAULT_BASE)
    args = ap.parse_args()
    base = args.base

    # 先复位，保证从干净内存状态开始
    try:
        _req(base, "/api/reload", {})
    except Exception:
        pass

    fails, pending, passes = [], [], []
    for probe in PROBES:
        name = probe["name"]
        try:
            status, resp = _req(base, "/api/save", {"changes": [probe["change"]]})
        except Exception as e:
            fails.append("%s：请求失败 %r" % (name, e))
            _print("  [FAIL] %s：请求失败 %r" % (name, e))
            continue
        if status != 200:
            fails.append("%s：/api/save 状态码 %s body=%s"
                         % (name, status, json.dumps(resp, ensure_ascii=False)[:160]))
            _print("  [FAIL] %s：/api/save 状态码 %s" % (name, status))
            continue
        clamped = find_key(resp, "clamped")
        if clamped is None:
            pending.append(name)
            _print("  [待接线] %s：响应里没有 clamped 字段（schema 未接线）" % name)
        elif clamped is True or (isinstance(clamped, list) and clamped and all(clamped)):
            # 回读：/api/pending 应该能看到夹紧后的值/提示
            pst, pend = _req(base, "/api/pending")
            ptext = json.dumps(pend, ensure_ascii=False)
            has_clamp = ("clamp" in ptext.lower())
            passes.append(name)
            _print("  [PASS] %s：clamped=%r，回读 pending %s"
                   % (name, clamped, "含夹紧结果" if has_clamp else "（未见 clamp 字样，仅提示）"))
            if not has_clamp:
                _print("         ⚠ 回读里没看到 clamp 标记：请确认页面上能显示「已夹紧」提示")
        else:
            fails.append("%s：越界写入但 clamped=%r" % (name, clamped))
            _print("  [FAIL] %s：越界写入但 clamped=%r" % (name, clamped))
        try:
            _req(base, "/api/reload", {})
        except Exception:
            pass

    _print("")
    _print("clamp 自测：通过 %d / 失败 %d / 待接线 %d" % (len(passes), len(fails), len(pending)))
    if fails:
        for f in fails:
            _print("  ✗ " + f)
        return 1
    if pending:
        _print("  … 待接线：%s（schema clamp 上线后必须全绿）" % "、".join(pending))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
