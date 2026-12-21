# -*- coding: utf-8 -*-
"""fix360 自测：挂载矩阵空挂点 a.preset 未判空 → 机炮读取失败（Cannot read properties of undefined (reading 'preset')）.

回归点（fix351 引入）：hpMatrixExpHtml / hpMatrixHtml 里
  const a=assn[s.index]; ... hpAmmoCount(meta, s.index, a.preset||'', blk)
当该预设没有占这个挂点（a === undefined）时抛 TypeError → 机炮挂载页整页渲染失败。
修：(a&&a.preset)||'' .

纯静态。用法：runtime\\python\\python.exe selftest_fix360.py
"""
import os
import sys
from pathlib import Path

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    p = root / "web/js/pages/air-hardpoints.js"
    s = p.read_text(encoding="utf-8")

    chk("hpAmmoCount 调用 2 处（矩阵 + 展开视图）", s.count("hpAmmoCount(meta, s.index,") == 2, s.count("hpAmmoCount(meta, s.index,"))
    chk("两处都改成 (a&&a.preset)||''（空挂点不再抛错）", s.count("hpAmmoCount(meta, s.index, (a&&a.preset)||'', blk)") == 2,
        s.count("hpAmmoCount(meta, s.index, (a&&a.preset)||'', blk)"))
    chk("旧的未判空写法 a.preset||'' 已不存在", "hpAmmoCount(meta, s.index, a.preset||''" not in s)
    chk("a=assn[s.index] 仍在（空挂点 a 为 undefined 是常态）", "const a=assn[s.index];" in s)
    chk("if(a&&blk) 分支内的 a.preset 仍安全（只有 a 存在才进）", s.count("data-preset=\"${esc(a.preset||'')}\"") >= 2)

    # 用 f-4f_kws_lv 的真实数据形态（21 个预设 / 11 个挂点，每个预设都有未占挂点）说明该路径必走
    chk("air.js 机炮失败 catch 仍在（toast 机炮读取失败）", "机炮读取失败" in (root / "web/js/pages/air.js").read_text(encoding="utf-8"))

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
