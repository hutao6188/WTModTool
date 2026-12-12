# -*- coding: utf-8 -*-
"""3D 装甲视图自测 —— 直接问服务端的 /api/mesh/<unit>，把关键数字打出来。

用法（服务端要在跑：python server.py）：
    F:\\WarThunderOffline\\runtime\\python\\python.exe selftest_mesh.py
    ... selftest_mesh.py us_m1_abrams            # 只看一台
    ... selftest_mesh.py --xray                  # 连 X 光内部模块一起验
    ... selftest_mesh.py --direct germ_pzkpfw_vi_ausf_b_tiger_iih   # 不起服务端

默认验两台：虎王 H（残骸最多）与斐迪南（固定战斗室、多层）。

验收项：
  1. 打印 顶点数 / 索引数 / 子块数 / bbox
  2. 按 layer 统计的部件数（外部 / 车体 / 内部 / 其它）
  3. destroyed 数量、默认藏了几个、只有残骸的几个
  4. 至少 10 个 submesh 能对到 DamageParts 里的部件名
  5. 每个子块都有合法 layer / bucket；分层计数加起来等于子块数
  6. 默认视图里"有完好版"的残骸必须被藏起来；被藏的必须是残骸
  7. 索引全部在顶点范围内、子块区间首尾相接铺满索引
"""
import sys
import gzip
import json
import urllib.request

# 控制台可能是 GBK（cmd 里 chcp 936）：编码不出来的字符替换掉，别让脚本自己崩
try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _mark(ch, fallback):
    try:
        ch.encode(sys.stdout.encoding or 'utf-8')
        return ch
    except Exception:
        return fallback


M_OK = _mark('\u2705', 'v')       # ✅
M_BAD = _mark('\u274c', 'x')      # ❌
M_WARN = _mark('\u26a0', '!')     # ⚠

PORT = 8850
UNITS = ['germ_pzkpfw_vi_ausf_b_tiger_iih', 'germ_panzerjager_tiger_p_ferdinand']
LAYERS = ('outer', 'hull', 'inner', 'other')
LAYER_CN = {'outer': '外部', 'hull': '车体', 'inner': '内部', 'other': '其它'}
BUCKETS = ('hull', 'turret', 'mask', 'other')


def fetch(unit, port=PORT, xray=False):
    url = 'http://127.0.0.1:%d/api/mesh/%s%s' % (
        port, urllib.parse.quote(unit), '?xray=1' if xray else '')
    with urllib.request.urlopen(url, timeout=600) as f:
        raw = f.read()
        # /api/mesh 走 _send_gz：带 Content-Encoding: gzip 返回压缩体，客户端要自己解
        # （urllib 不自动解压；不解就会 json 解码失败，报 "byte 0x8b"）
        if (f.headers.get('Content-Encoding') or '').lower() == 'gzip':
            raw = gzip.decompress(raw)
        return json.loads(raw.decode('utf-8'))


def direct(unit, xray=False):
    import wtlib as W
    import meshsrv
    pk = W.Package('aces', W.ACES)
    pk.open()
    W.refresh_rel_cache(pk)
    rel = pk.resolve('gamedata/units/tankmodels/%s.blk' % unit)
    t = pk.load(rel)
    top, groups, parts = W.armor_parts(t)
    page = {"unit": unit, "name": unit, "kind": "tank", "blk": rel,
            "model": W.gvt(t, 'model'), "parts": parts, "groups": [], "tree": top}
    return meshsrv.mesh_for(unit, page, use_xray=xray)


def check(data, xray=False):
    st = data['stats']
    ok = True
    subs = data['submeshes']
    print('载具：%s  （%s）' % (data.get('name'), data.get('unit')))
    print('模型：%s LOD%s  ＋ 车身 %s LOD%s（替身 LOD%s，跳过重复粗块 %d）'
          '  ＋ X光 %s   骨架 %s（%s 节点）' % (
              st.get('dmgResource'), st.get('dmgLod'), st.get('bodyResource'),
              st.get('bodyLod'), st.get('standinLod'), st.get('bodySkipped', 0),
              st.get('xrayResource') or '关', st.get('skeleton'), st.get('skeletonNodes')))
    print()
    print('  顶点数    %d' % st['vertices'])
    print('  索引数    %d' % st['indices'])
    print('  三角形    %d' % st['triangles'])
    print('  子块数    %d （可点选部件 %d，车身底图块 %d，完好替身 %d，X光模块 %d）' % (
        st['submeshes'], st['parts'], st['bodyBlocks'], st.get('standIns', 0),
        st.get('xraySubmeshes', 0)))
    bb = data['bbox']
    print('  bbox      min=(%.2f, %.2f, %.2f)  max=(%.2f, %.2f, %.2f)  尺寸 %.2f × %.2f × %.2f' % (
        bb[0][0], bb[0][1], bb[0][2], bb[1][0], bb[1][1], bb[1][2],
        bb[1][0] - bb[0][0], bb[1][1] - bb[0][1], bb[1][2] - bb[0][2]))
    print('  命中 DamageParts  %d / %d（%.0f%%）' % (
        st['matched'], st['submeshes'], 100 * st['matchRate']))
    print('  解码耗时 %d ms   缓存 %d 份   %s' % (
        data.get('elapsedMs', 0), data.get('cacheSize', 0),
        '内存命中' if data.get('cached') else '刚解出来'))

    # ---- 按 layer 统计
    lay = st.get('layers') or {}
    lt = st.get('layerTriangles') or {}
    print('\n  按 layer 统计的部件数：')
    for k in LAYERS:
        print('    %-6s(%s) %4d 个   三角 %7d' % (LAYER_CN[k], k, lay.get(k, 0), lt.get(k, 0)))
    print('  按部位统计：%s' % ('  '.join('%s=%d' % (k, (st.get('buckets') or {}).get(k, 0))
                                          for k in BUCKETS)))
    print('  状态：完好 %d / 残骸 %d   默认藏 %d   仅损毁模型可用 %d' % (
        st.get('intact', 0), st.get('destroyed', 0), st.get('hiddenByDefault', 0),
        st.get('onlyDestroyed', 0)))
    eng = st.get('engine') or {}
    print('  发动机：%s' % (eng.get('note') or '—'))
    print()
    for w in data.get('warnings') or []:
        print('  ' + M_WARN + ' ' + w)

    # ---- 1) 命中数
    if st['matched'] >= 10:
        print(M_OK + ' 命中 %d ≥ 10 个子块对上了 DamageParts 的部件名' % st['matched'])
    else:
        print(M_BAD + ' 只有 %d 个子块对上 DamageParts（<10）' % st['matched'])
        ok = False

    # ---- 2) 几何自洽
    n = len(data['vertices']) // 3
    bad = sum(1 for i in data['indices'] if i >= n)
    at = 0
    gaps = 0
    for s in subs:
        if s['start'] != at:
            gaps += 1
        at += s['count']
    if bad == 0 and at == len(data['indices']) and gaps == 0:
        print(M_OK + ' 几何自洽：索引无越界，%d 个子块区间首尾相接铺满 %d 个索引'
              % (len(subs), at))
    else:
        print(M_BAD + ' 几何不自洽：越界索引 %d，区间断裂 %d，登记 %d / 实际 %d'
              % (bad, gaps, at, len(data['indices'])))
        ok = False

    # ---- 3) 分层字段
    bad_layer = [s['name'] for s in subs if s.get('layer') not in LAYERS]
    bad_bucket = [s['name'] for s in subs if s.get('bucket') not in BUCKETS]
    total = sum(lay.get(k, 0) for k in LAYERS)
    if not bad_layer and not bad_bucket and total == len(subs):
        print(M_OK + ' 分层：%d 个子块都有合法 layer/bucket，%s 合计 %d = 子块数' % (
            len(subs), '/'.join(LAYER_CN[k] for k in LAYERS), total))
    else:
        print(M_BAD + ' 分层不对：非法 layer %d 个（%s），非法 bucket %d 个，计数合计 %d ≠ %d'
              % (len(bad_layer), ', '.join(bad_layer[:4]), len(bad_bucket), total, len(subs)))
        ok = False

    # ---- 4) 残骸规则
    wrong_hidden = [s['name'] for s in subs
                    if s.get('hiddenByDefault') and s.get('state') != 'destroyed']
    missed_hidden = [s['name'] for s in subs
                     if s.get('state') == 'destroyed' and not s.get('onlyDestroyed')
                     and not s.get('hiddenByDefault')]
    if not wrong_hidden and not missed_hidden:
        print(M_OK + ' 残骸规则：默认隐藏 %d 个残骸，%d 个"仅损毁可用"照显示并标注' % (
            st.get('hiddenByDefault', 0), st.get('onlyDestroyed', 0)))
    else:
        print(M_BAD + ' 残骸规则不对：被藏的非残骸 %d 个（%s），该藏没藏 %d 个（%s）' % (
            len(wrong_hidden), ', '.join(wrong_hidden[:3]),
            len(missed_hidden), ', '.join(missed_hidden[:3])))
        ok = False

    # ---- 5) 多层：至少两层有几何
    filled = [k for k in LAYERS if lay.get(k, 0) > 0]
    if len(filled) >= 2:
        print(M_OK + ' 分出 %d 层有几何：%s' % (len(filled), ' / '.join(LAYER_CN[k] for k in filled)))
    else:
        print(M_BAD + ' 只有一层有几何（%s），没法分层看' % (filled or '无'))
        ok = False

    # ---- 6) X 光
    if xray:
        if st.get('xraySubmeshes', 0) > 0:
            print(M_OK + ' X 光内部模块：%d 个子块，层 inner=%d' % (
                st['xraySubmeshes'], lay.get('inner', 0)))
            if not eng.get('submeshes'):
                print(M_WARN + ' X 光里没找到发动机子块（%s）' % (eng.get('note') or ''))
        else:
            print(M_BAD + ' 要了 X 光却没有内部模块子块')
            ok = False

    # ---- 7) 炮管：必须来自外观模型（`_dmg` 那套是损坏状态，炮口会散开）
    bars = [s for s in subs
            if 'barrel' in s['name'].lower() and 'machine' not in s['name'].lower()]
    if bars:
        b = max(bars, key=lambda x: max(x['bbox'][1][k] - x['bbox'][0][k] for k in range(3)))
        dims = sorted([b['bbox'][1][k] - b['bbox'][0][k] for k in range(3)], reverse=True)
        why = b.get('standInWhy')
        good = (b['source'] == 'body' and why == 'prefer_body'
                and 1.0 <= dims[0] <= 12.0 and dims[1] <= 0.9)
        if good:
            print(M_OK + ' 炮管 %s 来自外观模型（%s）：长 %.2f m，截面 %.3f × %.3f m，%d 三角' % (
                b['name'], why, dims[0], dims[1], dims[2], b['count'] // 3))
        else:
            print(M_BAD + ' 炮管 %s 不对：source=%s standInWhy=%s 尺寸 %.2f×%.2f×%.2f'
                  % (b['name'], b['source'], why, dims[0], dims[1], dims[2]))
            ok = False

    # ---- 8) 装甲板清单
    parts = [s for s in subs if s['role'] == 'part' and s['part']]
    print('\n其中 %d 个可点选并可改装甲（前 12）：' % len(parts))
    print('  %-30s %-6s %-12s %-26s %6s  %s' % (
        '模型节点', '层', '中文', 'DamageParts 部件', '三角', '厚度/质量/材质'))
    for s in parts[:12]:
        a = s.get('armor') or {}
        print('  %-30s %-6s %-12s %-26s %6d  %s / %s / %s' % (
            s['name'], LAYER_CN.get(s['layer'], s['layer']), s['cn'], s['part'],
            s['count'] // 3, a.get('thickness'), a.get('quality'), a.get('class')))
    return ok


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    use_direct = '--direct' in sys.argv
    use_xray = '--xray' in sys.argv
    units = args or UNITS
    if use_direct:
        sys.path.insert(0, r'E:\DSH\_wt\WTModTool')
        print('（--direct：不经过 HTTP，直接调 meshsrv）')
    all_ok = True
    for unit in units:
        print('=' * 96)
        try:
            if use_direct:
                data = direct(unit, xray=use_xray)
            else:
                print('（GET http://127.0.0.1:%d/api/mesh/%s%s）'
                      % (PORT, unit, '?xray=1' if use_xray else ''))
                data = fetch(unit, xray=use_xray)
        except Exception as e:
            print(M_BAD + ' %s 取不到网格：%s' % (unit, e))
            all_ok = False
            continue
        if not check(data, xray=use_xray):
            all_ok = False
        print()
    print('=' * 96)
    print(M_OK + ' 全部通过（%d 台）' % len(units) if all_ok else M_BAD + ' 有检查项失败')
    return 0 if all_ok else 1


if __name__ == '__main__':
    import urllib.parse
    sys.exit(main())
