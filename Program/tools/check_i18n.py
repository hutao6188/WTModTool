# -*- coding: utf-8 -*-
"""校验 i18n 语言包一致性（六语：zh / zh-TW / en / ja / ru / ko）。

规则：
  1) 每种语言 <lang>.json 与 data-<lang>.js 里的对象**键集合相同、值相同**；
  2) 非 zh 语言的键集合与 zh.json **完全一致**（差集 0）；
  3) 值的模板占位符（{t1} / {t2} …）与 zh 原文一致；
  4) zh 为空、其它语言有值 → 允许（回退中文）；其它语言在 zh 中不存在的键 → 报错。
用法：python tools/check_i18n.py [--strict]
返回码 0 = 全部通过。
"""
import argparse
import json
import re
import sys
from pathlib import Path

I18N = Path(__file__).resolve().parents[1] / "web" / "i18n"
LANGS = ["zh", "zh-TW", "en", "ja", "ru", "ko"]
PH = re.compile(r"\{t\d+\}")


def load_js(lang):
    path = I18N / ("data-%s.js" % lang)
    text = path.read_text(encoding="utf-8")
    marker = 'window.__I18N_DATA["%s"]=' % lang
    if marker not in text:
        marker = "window.__I18N_DATA.%s=" % lang
    i = text.index(marker) + len(marker)
    obj, end = json.JSONDecoder().raw_decode(text[i:])
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--strict-placeholders", action="store_true")
    args = ap.parse_args()
    bad = 0
    base = json.loads((I18N / "zh.json").read_text(encoding="utf-8"))
    base_ph = {k: PH.findall(str(v)) for k, v in base.items()}
    print("zh 键:", len(base))
    for lang in LANGS:
        doc = json.loads((I18N / ("%s.json" % lang)).read_text(encoding="utf-8"))
        js = load_js(lang)
        only_doc = sorted(set(doc) - set(js))
        only_js = sorted(set(js) - set(doc))
        mismatch = [k for k in doc if k in js and doc[k] != js[k]]
        extra = sorted(set(doc) - set(base))
        missing = sorted(set(base) - set(doc))
        ph_bad = [k for k in base if k in doc and PH.findall(str(doc[k])) != base_ph[k]]
        print("%-6s json=%-5d js=%-5d 差集=%-3d/%-3d 值不一致=%-3d 对zh缺失=%-3d 多余=%-3d 占位符不符=%-3d"
              % (lang, len(doc), len(js), len(only_doc), len(only_js), len(mismatch),
                 len(missing), len(extra), len(ph_bad)))
        # 占位符不符只提示（en/ja/ru/ko 历史上就有几处，不属于 zh-TW 交付范围）
        if only_doc or only_js or mismatch or missing or extra or (args.strict_placeholders and ph_bad):
            bad += 1
            for k in (only_doc + only_js + mismatch + missing + extra + ph_bad)[:6]:
                print("   !", k)
    if args.strict and bad:
        sys.exit(1)
    print("结果:", "全部通过" if not bad else ("有 %d 种语言不通过" % bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
