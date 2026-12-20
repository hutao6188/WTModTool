# -*- coding: utf-8 -*-
"""fix350/fix351 静态自测：挂载矩阵格里的数量 = 每挂架备弹（Weapon.bullets / 容器 bullets）.

（fix350 初版改成读 wpcost sum_weapons；fix351 按用户要求把 ＋1/－1 语义改成「备弹」后，
 显示也改为 slot.presets[].items 的 bullets / containerBullets。）
纯静态（不启浏览器/HTTP）。用法：runtime\\python\\python.exe selftest_fix350.py
"""
import os
import sys
import json
from pathlib import Path

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    s = (root / "web/js/pages/air-hardpoints.js").read_text(encoding="utf-8")

    chk("hpAmmoCount 助手存在（slot.presets[].items 的 bullets / containerBullets）",
        "function hpAmmoCount(meta, slotIndex, presetName, blk)" in s
        and "it.containerBullets" in s and "sl.presets" in s)
    chk("矩阵与展开视图都用 hpAmmoCount(meta, s.index, a.preset||'', blk)",
        s.count("const _swc=hpAmmoCount(meta, s.index, a.preset||'', blk);") == 2,
        s.count("const _swc=hpAmmoCount(meta, s.index, a.preset||'', blk);"))
    chk("旧的 hpSwCount（sum_weapons 口径）已移除", "hpSwCount" not in s and "m.weaponPresets" not in s)
    chk("hpAmmoCount 容错：找不到返回 null", "return null;" in s and "catch(_e){ return null; }" in s)
    chk("data-hp-n / hover-card 仍用 n（会展示 ×count）", 'data-hp-n="${n}"' in s and "hpItemCardHtml(HP_INFO[blk],blk,n)" in s)
    chk("＋1/－1 改调 pylon_bullets_delta（不再调 preset_group_set_ammo）",
        s.count("kind:'pylon_bullets_delta'") >= 4 and "name:d.hpAddMore" not in s and "name:btn.dataset.hpAddMore" not in s,
        s.count("kind:'pylon_bullets_delta'"))
    chk("矩阵 －1 用 data-hp-ammo-minus；展开「删除」保留 data-hp-set-ammo（旧语义）",
        'data-hp-ammo-minus="${esc(p.name||\'\')}"' in s and "data-hp-set-ammo" in s and "data-hp-ammo-minus]')" in s)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
