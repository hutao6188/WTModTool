"""载具显示名解析：优先 lang/units.csv 官方中文名，其次 data/*.json，最后美化 ID。

数据来源（离线包里已带）：
  1. client/lang.vromfs.bin → lang/units.csv   主来源：全载具官方中文名
      键 = `<unit_id>_shop` / `_1` / `_0`，第 10 列是简体中文。
      优先级 `_shop`（市场名，如「虎王」）> `_1`（短名）> `_0`（全名）；
      `_2`（「重型坦克 / 自行火炮」这类类别名）不采用。
  2. data/market-catalog.json   -> { unit: {title} }（兜底）
  3. data/store-catalog.json    -> { pack: {units, unitTitles} }（兜底）
  4. data/unit-catalog.json     -> units 里可能有 name/title（兜底）
"""
import csv
import io
import json
import re
from pathlib import Path

from gameloc import GAME
DATA = GAME / "data"
LANG = GAME / "client/lang.vromfs.bin"

_cache = None

# 中文名里夹带的零宽字符（零宽空格 / 零宽不连字 / BOM）去掉，否则表格里会冒问号
_ZERO = re.compile(r"[\u200b\u200c\u200d\ufeff]")

# 游戏把「国家旗」直接画在载具名前：▀(U+2580) ▄(U+2584) ▅(U+2585) ◘(U+25D8) ◄(U+25C4) …
# 全都在「方块元素 U+2580–U+259F」「几何图形 U+25A0–U+25FF」两个区段里。
# 不清掉的话界面会显示「◄F-35A」「▀加福德」（2.62 的 7 台多国 F-35 变体全是这样）。
# 只剥**开头**的旗形串，中间的同区段字符不动（万一某国文字里真用到）。
_FLAG_GLYPH = re.compile(r"^[\u2580-\u259f\u25a0-\u25ff\u2b00-\u2bff\ufe0f\s]+")


def _clean(s):
    return _FLAG_GLYPH.sub("", _ZERO.sub("", str(s or ""))).strip()


def _load_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def _load_lang():
    """从 lang.vromfs.bin 的 lang/units.csv 读官方中文名 -> {unit_id_lower: 中文名}。

    只收 `<base>_shop` / `_1` / `_0` 三种后缀；同一 base 命中多个时按
    `_shop` > `_1` > `_0` 取优先级最高的那条。
    """
    out = {}
    try:
        import wtlib as W
        pkg = W.Package('lang', W.LANG)
        pkg.open()
        raw = pkg.raw('lang/units.csv').decode('utf-8-sig', 'replace')
    except Exception:
        return out
    rank = {'_shop': 0, '_1': 1, '_0': 2}
    for row in csv.reader(io.StringIO(raw), delimiter=';'):
        if not row or not row[0]:
            continue
        key = row[0].strip()
        zh = _clean(row[10]) if len(row) > 10 else ''
        if not zh:
            continue
        for suf, r in rank.items():
            if key.endswith(suf):
                base = key[:-len(suf)].lower()
                old = out.get(base)
                if old is None or r < old[0]:
                    out[base] = (r, zh)
                break
    return {k: v[1] for k, v in out.items()}


def _walk_titles(obj, out):
    """递归找 {unit, title} 形式的条目（兜底用）。"""
    if isinstance(obj, dict):
        unit = obj.get("unit")
        title = obj.get("title") or obj.get("name") or obj.get("displayName")
        if isinstance(unit, str) and isinstance(title, str) and title.strip():
            out.setdefault(unit.lower(), title.strip())
        for v in obj.values():
            _walk_titles(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_titles(v, out)


def build():
    global _cache
    if _cache is not None:
        return _cache
    names = _load_lang()

    def iter_entries(j):
        """兼容 {items:{...}} 与 {...} 两种结构。"""
        if not isinstance(j, dict):
            return []
        inner = j.get("items")
        if isinstance(inner, dict):
            return list(inner.items())
        return list(j.items())

    mc = _load_json(DATA / "market-catalog.json")
    for k, v in iter_entries(mc):
        if isinstance(v, dict):
            t = v.get("title")
            u = v.get("unit") or k
            if isinstance(u, str) and isinstance(t, str) and t.strip():
                names.setdefault(u.lower(), t.strip())

    sc = _load_json(DATA / "store-catalog.json")
    for k, v in iter_entries(sc):
        if not isinstance(v, dict):
            continue
        units = v.get("units") or ([v.get("unit")] if v.get("unit") else [])
        titles = v.get("unitTitles") or []
        for u, t in zip(units, titles):
            if isinstance(u, str) and isinstance(t, str) and t.strip():
                names.setdefault(u.lower(), t.strip())

    uc = _load_json(DATA / "unit-catalog.json")
    if isinstance(uc, dict):
        units = uc.get("units")
        if isinstance(units, dict):
            for k, v in units.items():
                if isinstance(v, dict):
                    t = v.get("name") or v.get("title")
                    if isinstance(t, str) and t.strip():
                        names.setdefault(str(k).lower(), t.strip())
        _walk_titles(uc, names)

    _cache = names
    return names


# ------------------------------------------------------------------ 武器友好名
# 来源（离线包里已带）：
#   1. lang/units_weaponry.csv   主来源：weapons/<id> 全名 / <id> 短名
#       键形态实测：weapons/us_aim9l_sidewinder → 「AIM-9L 响尾蛇 空对空导弹」
#                   us_aim9l_sidewinder        → 「AIM-9L」（短名，兜底）
#                   weapons/de_sc50            → 「50 千克 SC50JA 炸弹」
#                   weapons/countermeasure_chaff_only → 「干扰箔 (对抗措施)」
#   2. lang/units_modifications.csv  modification/<id>（改装件/弹链名）
#   3. lang/units.csv（build()）      unit id 恰好也是武器 id 时的最后兜底
_weapon_cache = None


def _load_weapon_lang():
    """lang/units_weaponry.csv + units_modifications.csv → {裸id_lower: 中文名}。

    统一把各种键形态（weapons/<id>、modification/<id>、裸 <id>、<prefix>_launcher_*/name）
    剥成裸 id；全名（weapons/<id>）优先于短名（裸 <id>）。跳过 /short、/desc 与 header 行。
    """
    full, short, mods = {}, {}, {}
    try:
        import wtlib as W
        pkg = W.Package('lang', W.LANG)
        pkg.open()
        for rel in ('lang/units_weaponry.csv', 'lang/units_modifications.csv'):
            try:
                raw = pkg.raw(rel).decode('utf-8-sig', 'replace')
            except Exception:
                continue
            for row in csv.reader(io.StringIO(raw), delimiter=';'):
                if not row or not row[0]:
                    continue
                key = row[0].strip().strip('"')
                zh = _clean(row[10]) if len(row) > 10 else ''
                if not zh or key.startswith('<'):
                    continue
                if '/short' in key or '/desc' in key:
                    continue
                if key.startswith('weapons/'):
                    base = key[len('weapons/'):]
                    if base and '/' not in base:
                        full.setdefault(base.lower(), zh)
                elif key.startswith('modification/'):
                    base = key[len('modification/'):]
                    if base and '/' not in base:
                        mods.setdefault(base.lower(), zh)
                elif '/' not in key:
                    short.setdefault(key.lower(), zh)
                elif key.endswith('/name'):
                    short.setdefault(key[:-5].lower(), zh)
    except Exception:
        pass
    out = {}
    out.update(short)
    out.update(mods)
    out.update(full)          # 全名最后覆盖，优先级最高
    return out


def weapon_map():
    """{裸id_lower: 中文名} —— 武器友好名（惰性构建一次后缓存）。"""
    global _weapon_cache
    if _weapon_cache is None:
        m = _load_weapon_lang()
        # lang/units.csv（build()）兜底：unit id 恰好也是武器 id 时也能命中官方名
        for k, v in build().items():
            m.setdefault(k.lower(), v)
        _weapon_cache = m
    return _weapon_cache


def weapon_cn(key):
    """blk 文件名 / bulletName / sum_weapons 键 → 官方中文名（无则 None）。

    自动剥目录、.blk 后缀；不做前缀剥离（bombguns_/rocketguns_ 这类由调用方自己试）。
    """
    if not key:
        return None
    k = str(key).replace('\\', '/').rsplit('/', 1)[-1]
    if k.lower().endswith('.blk'):
        k = k[:-4]
    return weapon_map().get(k.lower())


def prettify(uid):
    """无法命中译文时，把 ID 变成可读形式。"""
    s = uid
    # 舰船海军前缀（uss_/ijn_/hms_/ital_，实测出现在老格式舰 ID 里）→ 记下可读前缀，
    # 先剥掉（让舰种代号顶到开头），最后再拼回，否则 uss_bb_arizona 会变成「USS BB arizona」。
    naval = ""
    for pre, repl in (("uss_", "USS "), ("ijn_", "IJN "), ("hms_", "HMS "),
                      ("ital_", "Italian ")):
        if s.startswith(pre):
            naval = repl
            s = s[len(pre):]
            break
    # 国家前缀剥离（坦克用）
    for pre in ("germ_", "us_", "ussr_", "uk_", "jp_", "cn_", "it_", "fr_", "sw_", "il_"):
        if s.startswith(pre):
            s = s[len(pre):]
            break

    # 舰船舰种：全词 + 舰种代号（前缀剥掉后舰种代号顶到开头，如 germ_bb_tirpitz → bb_tirpitz）
    for a, b in (("aircraftcarrier", "Aircraft Carrier "), ("battleship", "Battleship "),
                 ("cruiser", "Cruiser "), ("destroyer", "Destroyer "), ("frigate", "Frigate ")):
        s = s.replace(a, b)
    for code, name in (("cvl_", "Light Carrier "), ("cv_", "Carrier "), ("bb_", "Battleship "),
                       ("ca_", "Cruiser "), ("cl_", "Light Cruiser "), ("dd_", "Destroyer "),
                       ("pt_", "PT "), ("tb_", "Torpedo Boat "), ("sub_", "Submarine "),
                       ("lcvp", "LCVP "), ("lst", "LST ")):
        if s.startswith(code):
            s = name + s[len(code):]
            break

    # 常见车型缩写
    repl = [
        ("pzkpfw_vi_ausf_b_", "Pz.Kpfw. VI Ausf. B "),
        ("pzkpfw_vi_ausf_e_", "Pz.Kpfw. VI Ausf. E "),
        ("pzkpfw_vi_ausf_h1_", "Pz.Kpfw. VI Ausf. H1 "),
        ("pzkpfw_iv_", "Pz.Kpfw. IV "),
        ("pzkpfw_iii_", "Pz.Kpfw. III "),
        ("pzkpfw_ii_", "Pz.Kpfw. II "),
        ("pzkpfw_", "Pz.Kpfw. "),
        ("tiger_iih", "Tiger II (H)"),
        ("tiger_iip", "Tiger II (P)"),
        ("tiger_ii", "Tiger II"),
        ("tiger_h1", "Tiger H1"),
        ("tiger_e", "Tiger E"),
        ("_sla", " (Sla.16)"),
        ("_kwk46", " (KwK 46)"),
        ("jagdtiger", "Jagdtiger"),
        ("t_34_", "T-34 "),
        ("m4a", "M4A"),
    ]
    for a, b in repl:
        if a in s:
            s = s.replace(a, b)
    s = s.replace("_", " ").strip()
    # 罗马数字与缩写大写修正
    for a, b in ((" Iih", " II (H)"), (" Iip", " II (P)"), (" Ii ", " II "), (" Iii", " III"), (" Iv", " IV")):
        s = s.replace(a, b)
    parts = [w.upper() if len(w) <= 3 and w.isalpha() else w for w in s.split()]
    return (naval + " ".join(parts)).strip()


def display(uid, with_id=True):
    u = str(uid or "").lower()
    n = build().get(u)
    if not n and "-" in u:
        n = build().get(u.replace("-", "_"))
    if n:
        return n
    return prettify(uid)
