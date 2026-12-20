# -*- coding: utf-8 -*-
"""fix346 自测：1.4 数值输入 单位/合法范围/示例 placeholder + 越界即时标红（glossary.js）.

纯静态（不启浏览器/HTTP）。用法：runtime\\python\\python.exe selftest_fix346.py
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
    g = (root / "web/js/shared/glossary.js").read_text(encoding="utf-8")
    chk("_validateGlossEl 定义 + 越界红色 outline", "function _validateGlossEl(el)" in g and "#f87171" in g and "超出范围" in g)
    chk("范围写入 data-gloss-min/max", "el.dataset.glossMin = String(rng[0])" in g and "el.dataset.glossMax = String(rng[1])" in g)
    chk("单位/范围小字 gloss-unit 插到输入框后", "className = 'gloss-unit'" in g or "className='gloss-unit'" in g)
    chk("示例 placeholder", "el.placeholder = String(e.example)" in g)
    chk("title 含 范围+示例", "例 ' + e.example" in g and "rng[0] + '~' + rng[1]" in g)
    chk("onEdit 里调用 _validateGlossEl（输入时即时）", "_validateGlossEl(el);   // fix346" in g)
    chk("对已登记字段初始也校验一次", "_validateGlossEl(el);\n        }" in g)
    doc = json.loads((root / "data/field-glossary.json").read_text(encoding="utf-8"))
    ents = doc.get("entries") or []
    chk("glossary 数据仍有 range 条目 + example", any(e.get("range") for e in ents) and any(e.get("example") for e in ents),
        len(ents))
    chk("FIELD_SEL 仍存在（未破坏映射）", "const FIELD_SEL" in g)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
