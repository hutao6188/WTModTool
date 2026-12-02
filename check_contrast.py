# -*- coding: utf-8 -*-
"""扫描 index.html 的 CSS，检查「背景色 / 文字色」配对的对比度与色调差异。
规则：
  1. WCAG 对比度：正文 >= 4.5，徽章/大字号 >= 3.0
  2. 明度差 |L_bg - L_text| >= 0.45（防"浅底浅字"）
  3. 同色调（色相差 < 25°）时，明度差必须 >= 0.55
用法：python check_contrast.py [index.html]
"""
import sys, re, colorsys
from pathlib import Path

NAMED = {
    'white': '#ffffff', 'black': '#000000', 'transparent': None, 'inherit': None,
    'var': None, 'currentcolor': None,
}


def parse_color(s):
    """返回 (r,g,b) 0~1，解析失败返回 None"""
    if not s:
        return None
    s = s.strip().lower()
    if s in NAMED:
        v = NAMED[s]
        return None if v is None else parse_color(v)
    m = re.fullmatch(r'#([0-9a-f]{3})', s)
    if m:
        h = m.group(1)
        return tuple(int(c * 2, 16) / 255 for c in h)
    m = re.fullmatch(r'#([0-9a-f]{6})([0-9a-f]{2})?', s)
    if m:
        h = m.group(1)
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    m = re.fullmatch(r'rgba?\(([^)]+)\)', s)
    if m:
        parts = [p.strip() for p in m.group(1).split(',')]
        try:
            rgb = [float(parts[i]) / 255 for i in range(3)]
            return tuple(rgb)
        except (ValueError, IndexError):
            return None
    return None


def lum(rgb):
    def f(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (f(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def hue_sat(rgb):
    h, l, s = colorsys.rgb_to_hls(*rgb)
    return h * 360, s, l


def rel_l(rgb):
    return colorsys.rgb_to_hls(*rgb)[1]


def css_rules(css_text):
    """粗略切出 selector { decls }，忽略 @media 内层维度（照样能匹配到）"""
    out = []
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', css_text):
        sel = m.group(1).strip().replace('\n', ' ')
        if sel.startswith('@'):
            continue
        body = m.group(2)
        out.append((sel, body))
    return out


def merged_rules(css_text):
    """按层叠合并：同一 selector 的后出现声明覆盖先出现的（与浏览器一致）"""
    order, merged = [], {}
    for sel, body in css_rules(css_text):
        if sel not in merged:
            order.append(sel)
            merged[sel] = {}
        merged[sel].update(declarations(body))
    return [(s, merged[s]) for s in order]


def declarations(body):
    d = {}
    for part in body.split(';'):
        if ':' not in part:
            continue
        k, v = part.split(':', 1)
        k, v = k.strip().lower(), v.strip()
        if k and v:
            d[k] = v
    return d


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name('web') / 'index.html'
    html = path.read_text(encoding='utf-8', errors='replace')
    html = re.sub(r'/\*.*?\*/', '', html, flags=re.S)  # 先去注释，避免注释混进选择器

    # 1) 收集 :root 变量
    variables = {}
    for sel, body in css_rules(html):
        if ':root' in sel:
            for k, v in declarations(body).items():
                if k.startswith('--'):
                    variables[k] = v

    def resolve(val, depth=0):
        if depth > 6 or not val:
            return None
        m = re.fullmatch(r'var\(\s*(--[\w-]+)\s*(?:,\s*([^)]+))?\)', val.strip())
        if m:
            name, fallback = m.group(1), m.group(2)
            if name in variables:
                return resolve(variables[name], depth + 1)
            return resolve(fallback, depth + 1) if fallback else None
        return parse_color(val)

    issues, checked = [], 0
    for sel, decls in merged_rules(html):
        bg_raw = None
        for key in ('background-color', 'background'):
            if key in decls:
                bg_raw = decls[key]
                break
        fg_raw = decls.get('color')
        if not bg_raw or not fg_raw:
            continue
        bg_val = bg_raw.split()[0] if ' ' not in bg_raw.strip() else bg_raw.strip()
        bg = resolve(bg_val)
        fg = resolve(fg_raw)
        if not bg or not fg:
            continue
        checked += 1
        cr = contrast(bg, fg)
        dl = abs(rel_l(bg) - rel_l(fg))
        hb, sb, lb = hue_sat(bg)
        hf, sf, lf = hue_sat(fg)
        dh = min(abs(hb - hf), 360 - abs(hb - hf))
        same_tone = (dh < 25) and (sb > 0.15) and (sf > 0.15)

        big_text = re.search(r'\.badge|\.tag|\.chip|th\b|\.tg\b', sel) is not None
        need = 3.0 if big_text else 4.5

        problems = []
        if cr < need:
            problems.append('对比度 %.2f < %.1f' % (cr, need))
        if dl < 0.45:
            problems.append('明度差 %.2f < 0.45' % dl)
        if same_tone and dl < 0.55:
            problems.append('同色调(dh=%.0f°)且明度差 %.2f < 0.55' % (dh, dl))
        if problems:
            issues.append((sel, bg_raw.strip(), fg_raw.strip(), problems))

    print('检查文件：%s' % path)
    print('参与检查的规则数：%d' % checked)
    if not issues:
        print('\n全部通过：没有「文字与底色同色调」或对比度不足的情况。')
        return 0
    print('\n发现 %d 处问题：\n' % len(issues))
    for sel, bg, fg, probs in issues:
        print('  %-42s bg=%-10s fg=%-10s  %s' % (sel[:42], bg, fg, '；'.join(probs)))
    return 1


if __name__ == '__main__':
    sys.exit(main())


