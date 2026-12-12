# -*- coding: utf-8 -*-
"""前端自测 —— 不打开浏览器，只做「能不能过编译 + 纯函数对不对」。

用法：
    python selftest_js.py            # 全部检查（找不到 node 就报错退出 1）
    python selftest_js.py --quiet    # 只报结果

做两件事：
  1. **语法**：把前端源码逐段 `node --check`（等价于浏览器解析，语法错会在这里挂）：
       * index.html 里的内联脚本（importmap 那段是 JSON，跳过）；
       * web/js/** 下所有外置脚本（重构 B3 之后脚本主要在这里）。
  2. **纯函数**：用打桩的 three.js / OrbitControls 在 node 里真的 import
     viewer3d.js（不建渲染器、不开 WebGL），验证
       * qualityColor 的蓝→绿→红映射
       * 透明度常量（需求：默认 0.55~0.65、hover/选中 0.9、滑杆 0.2~1.0）
       * 筛选规则 visibleByRules（层 / 部位 / 搜索 / 只显示有装甲的 / 残骸 / 车体底图）
       * window.WT3D 暴露的方法齐不齐

向后兼容（重构 B3 过渡期）：
  * 以前所有前端逻辑都在 index.html 的内联脚本里，现在逐步外置到 web/js/**。
    本脚本会把「index.html + web/js/** 全部脚本」拼成一份**前端源码文本**，
    再用原来的 extract_function / extract_const / 结构断言逻辑扫这份文本，
    所以壳化前后都能跑：web/js 不存在时自动退回只读 index.html。
  * 拼接顺序：先按 index.html 里 `<script src="...">` 的出现顺序，其次按路径排序；
    同一文件只算一次。
  * 临时目录：优先 $env:WT_TMP，其次 Program/work/_selftest_tmp、系统 TEMP；
    环境不允许写系统 temp 时也不会崩。
  找不到 node 时打印找过的路径并以 1 退出（不许"大概能过"）。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'web'
HTML = WEB / 'index.html'

# 控制台可能是 GBK（cmd 里 chcp 936）：编码不出来的字符替换掉，别让脚本自己崩
try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _mark(ok_char, ascii_fallback):
    try:
        ok_char.encode(sys.stdout.encoding or 'utf-8')
        return ok_char
    except Exception:
        return ascii_fallback


M_OK = _mark('\u2705', 'v')      # ✅
M_BAD = _mark('\u274c', 'x')     # ❌
M_WARN = _mark('\u26a0', '!')    # ⚠

THREE_STUB = '''/* three.js 打桩：只为在 node 里 import viewer3d.js，不参与渲染 */
class Dummy { constructor(...a) { this.args = a; } }
export const Vector2 = Dummy, Vector3 = Dummy, Color = Dummy, Box3 = Dummy;
export const BufferGeometry = Dummy, BufferAttribute = Dummy, Mesh = Dummy;
export const MeshStandardMaterial = Dummy, LineBasicMaterial = Dummy;
export const EdgesGeometry = Dummy, LineSegments = Dummy, Scene = Dummy;
export const PerspectiveCamera = Dummy, WebGLRenderer = Dummy;
export const HemisphereLight = Dummy, DirectionalLight = Dummy, Raycaster = Dummy;
export const MOUSE = { ROTATE: 0, DOLLY: 1, PAN: 2 };
export const DoubleSide = 2;
export default {};
'''

ORBIT_STUB = '''export class OrbitControls { constructor() {} update() {} }
export default { OrbitControls };
'''

# 真 three.js 跑的几何检查：拿 vendor/three.module.js（原封不动的那份）建几何、
# 打一条射线、抽一次轮廓线 —— 验的是"点选映射"和"轮廓线只取这一段"这两个最容易错的地方。
GEOMETRY_PROBE = r'''/* 几何检查：真 three.js，无 WebGL */
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';

globalThis.window = {};
globalThis.self = globalThis.window;
let bad = 0;
const t = (name, cond, extra) => {
  if (!cond) bad++;
  console.log('  %s %s%s', cond ? 'OK  ' : 'FAIL', name, extra === undefined ? '' : '   ' + extra);
};

const THREE = await import(pathToFileURL(process.argv[2]).href);
const mod = await import('./viewer3d-real.mjs');
const data = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

/* 完全照 viewer3d.show() 的搭法建几何 */
const verts = Float32Array.from(data.vertices);
const idx = Uint16Array.from(data.indices);
const geo = new THREE.BufferGeometry();
geo.setAttribute('position', new THREE.BufferAttribute(verts, 3));
geo.setIndex(new THREE.BufferAttribute(idx, 1));
geo.computeVertexNormals();
geo.computeBoundingSphere();
const mats = data.submeshes.map((s, i) => {
  const m = new THREE.MeshStandardMaterial();
  geo.addGroup(s.start, s.count, i);
  return m;
});
const mesh = new THREE.Mesh(geo, mats);
const subs = data.submeshes;
const down = new THREE.Vector3(0, -1, 0);
const shoot = (x, z) => {
  const rc = new THREE.Raycaster(new THREE.Vector3(x, 9, z || 0), down.clone());
  return rc.intersectObject(mesh, false);
};

/* ---- 1) 多材质 + groups 下 faceIndex 能不能定位到正确的子块 */
let hits = shoot(data.probe[0][0], data.probe[0][1]);
t('顶部打下去能命中', hits.length > 0, 'hits=' + hits.length);
const i0 = mod.pickFromHits(subs, hits, () => true);
t('faceIndex → 子块 0（多材质 groups 的绝对三角形序号）', i0 === 0,
  'faceIndex=' + (hits[0] && hits[0].faceIndex) + ' → ' + i0);
const i1 = mod.pickFromHits(subs, shoot(data.probe[1][0], data.probe[1][1]), () => true);
t('打第二块盒子 → 子块 1', i1 === 1, '→ ' + i1);
const i2 = mod.pickFromHits(subs, shoot(data.probe[2][0], data.probe[2][1]), () => true);
t('打第三块盒子 → 子块 2', i2 === 2, '→ ' + i2);
const iBad = mod.submeshAtFace(subs, 999999);
t('区间外的 faceIndex → -1', iBad === -1, '→ ' + iBad);
t('pickFromHits 打空 → -1', mod.pickFromHits(subs, [], () => true) === -1);

/* ---- 2) 被筛掉的子块点不到：
 *    three.js 的射线本身不看 material.visible，所以靠 pickFromHits 的可见性过滤 */
const gridHits = shoot(data.probe[0][0], data.probe[0][1]);
const onlyHidden = gridHits.every(h => mod.submeshAtFace(subs, h.faceIndex) === 0);
const skipped = mod.pickFromHits(subs, gridHits, i => i !== 0);
t('这一条射线上只有被筛掉的子块 0', onlyHidden);
t('筛掉子块 0 后 pickFromHits 返回 -1（点不到被隐藏的块）', skipped === -1, '→ ' + skipped);
t('不筛的时候同一射线还能点到 0', mod.pickFromHits(subs, gridHits, () => true) === 0);

/* ---- 3) EdgesGeometry 只抽这一段的棱，且顶点都落在该子块 bbox 里 */
const s0 = subs[0];
const eg = mod.buildRangeEdges(geo, s0.start, s0.count);
t('轮廓线建出来了', !!eg && eg.getAttribute('position').count > 0,
  eg ? eg.getAttribute('position').count + ' 个顶点' : 'null');
if (eg) {
  const p = eg.getAttribute('position');
  let inside = true, minX = 1e9, maxX = -1e9;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i);
    minX = Math.min(minX, x); maxX = Math.max(maxX, x);
    const e = 1e-4;
    if (x < s0.bbox[0][0] - e || x > s0.bbox[1][0] + e ||
        y < s0.bbox[0][1] - e || y > s0.bbox[1][1] + e ||
        z < s0.bbox[0][2] - e || z > s0.bbox[1][2] + e) inside = false;
  }
  t('轮廓顶点全部落在子块 0 的 bbox 内（没有吃到别的子块）', inside,
    'x∈[' + minX.toFixed(2) + ',' + maxX.toFixed(2) + ']');
  t('轮廓没把整块网格的边都算进来', p.count < geo.getAttribute('position').count * 2,
    p.count + ' < ' + (geo.getAttribute('position').count * 2));
}
const s1 = subs[1];
const eg1 = mod.buildRangeEdges(geo, s1.start, s1.count);
let x1min = 1e9;
if (eg1) {
  const p = eg1.getAttribute('position');
  for (let i = 0; i < p.count; i++) x1min = Math.min(x1min, p.getX(i));
}
t('子块 1 的轮廓在子块 1 那边（x≈' + s1.bbox[0][0].toFixed(1) + ' 起）',
  !!eg1 && x1min > s1.bbox[0][0] - 1e-4, 'xmin=' + (eg1 ? x1min.toFixed(2) : 'null'));

console.log(bad === 0 ? '\n  几何检查全部通过' : '\n  几何检查失败 ' + bad + ' 项');
process.exit(bad === 0 ? 0 : 1);
'''


# UI 冒烟：把 index.html 里 3D 页的渲染函数原地抠出来，用假 DOM + 假数据跑一遍。
# 抓的是"模板里有 undefined / 分支走错 / 表格联动失效"这类 node --check 查不出的问题。
UI_SMOKE = r'''/* UI 冒烟：真源码 + 假 DOM */
let bad = 0;
const t = (name, cond, extra) => {
  if (!cond) bad++;
  console.log('  %s %s%s', cond ? 'OK  ' : 'FAIL', name, extra === undefined ? '' : '   ' + extra);
};

/* ---- 假 DOM */
const els = new Map();
function mkEl(sel) {
  return {
    sel, innerHTML: '', textContent: '', value: '', checked: false, style: {}, dataset: {},
    classList: {
      _s: new Set(),
      toggle(c, on) { if (on === undefined) on = !this._s.has(c); on ? this._s.add(c) : this._s.delete(c); return on; },
      add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); }, contains(c) { return this._s.has(c); },
    },
    addEventListener() {}, setAttribute() {}, scrollIntoView() {}, onclick: null,
  };
}
globalThis.document = {
  querySelector: s => { if (!els.has(s)) els.set(s, mkEl(s)); return els.get(s); },
  querySelectorAll: () => [],
};
const $ = s => document.querySelector(s);
const $$ = s => [];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const num = v => (v === null || v === undefined || v === '') ? '' : v;
function toast() {}
/* i18n：真实页面由 /i18n/i18n.js 提供全局 I18N；冒烟里翻译键原样返回即可
   （index.html 的渲染函数已经改成 I18N.t(...)，没有这个 stub 会 ReferenceError） */
const I18N = { t: k => k, apply() {}, lang: 'zh' };
let ARMOR_MATERIALS = [];
const HP_FACTOR = 0.885;
const hpShow = v => (v === null || v === undefined || v === '') ? '' : num(v * HP_FACTOR);
globalThis.window = {
  WT3D: {
    qualityColor: () => 0x16a34a,
    isVisible: i => i !== 1,          // 把第 2 个子块当成"被筛掉"，验表格联动
    setArmorQuality() {}, selectSub() {},
  },
};

/* ---- 假数据：覆盖 完好 / 残骸(默认藏) / 仅损毁 / 替身 / 粗块 / 发动机 六种分支 */
const ARM = (th, q, cls) => ({ thickness: th, quality: q, class: cls, max: null,
  inherited: { thickness: false, quality: true, class: false, max: false } });
let A = { unit: 'germ_test', name: '测试车', model: 'test_model',
  engine: { horsePowers: 625, maxRPM: 2600, minRPM: 600 } };
let V3SEL = null;
let BATCH_ERA = new Set();
const SUB = (o) => Object.assign({
  cn: '', part: null, group: null, zone: 'side', zoneLabel: '侧面组',
  layer: 'outer', layerLabel: '外部', layerWhy: '名字以 ex_ 开头', bucket: 'hull', bucketLabel: '车体',
  state: 'intact', role: 'part', source: 'dmg', suffix: 'dmg', base: 'x',
  module: false, engine: false, onlyDestroyed: false, hiddenByDefault: false,
  standInFor: null, siblingIntact: false, armor: null, start: 0, count: 3,
  bbox: [[-1, 0, -1], [1, 1, 1]],
}, o);
let V3 = {
  unit: 'germ_test', name: '测试车', model: 'test_model', xray: false,
  stats: {
    triangles: 6, submeshes: 6, matched: 4, vertices: 8, indices: 18,
    layers: { outer: 3, hull: 1, inner: 1, other: 1 },
    layerTriangles: { outer: 4, hull: 1, inner: 1, other: 0 },
    buckets: { hull: 5, turret: 0, mask: 0, other: 1 },
    destroyed: 2, intact: 4, onlyDestroyed: 1, hiddenByDefault: 1,
    engine: { note: '该车 _dmg 不含发动机网格；_xray 骨架里有 engine_xray', submeshes: 1 },
  },
  submeshes: [
    SUB({ name: 'ex_armor_l_01_dmg', cn: '附加装甲', part: 'ex_armor_l_01_dm', group: 'body_shields',
          state: 'intact', armor: ARM(30, 1.0, 'tank_traks') }),
    SUB({ name: 'ex_armor_l_02_dstr', cn: '附加装甲', part: 'ex_armor_l_02_dm', group: 'body_shields',
          state: 'destroyed', suffix: 'dstr', hiddenByDefault: true, siblingIntact: true,
          armor: ARM(30, 1.0, 'tank_traks') }),
    SUB({ name: 'ex_lantern_dstr', cn: '车灯', part: 'ex_lantern_dm', group: 'body_shields',
          state: 'destroyed', suffix: 'dstr', onlyDestroyed: true,
          armor: ARM(4, 1.0, 'tank_structural_steel') }),
    SUB({ name: 'ex_armor_l_03', cn: '附加装甲', part: 'ex_armor_l_03_dm', group: 'body_shields',
          role: 'body', source: 'body', suffix: null, standInFor: 'ex_armor_l_03',
          armor: ARM(30, 1.2, 'tank_traks') }),
    SUB({ name: '@root', cn: '车体主结构', role: 'body', source: 'body', suffix: null,
          layer: 'hull', layerLabel: '车体', layerWhy: '车身外形粗块（骨骼 @root）' }),
    SUB({ name: 'engine_xray', cn: '发动机', part: 'engine_dm', group: 'power_block',
          layer: 'inner', layerLabel: '内部', layerWhy: '组 power_block（内部件）',
          source: 'xray', suffix: 'xray', module: true, engine: true,
          armor: ARM(150, 1.0, 'armor_tank_engine') }),
  ],
};
V3SEL = null;

/*__EXTRACTED__*/

/* ---- v3Shell：筛选栏 / 图例 / 默认值 */
const shell = v3Shell();
t('v3Shell 有筛选栏', shell.includes('class="v3d-filters"'));
t('v3Shell 透明度滑杆是 0.2~1', shell.includes('id="v3-op" min="0.2" max="1"'));
t('v3Shell 默认透明度 60%', shell.includes('value="0.6"') && shell.includes('id="v3-opv">60%'));
t('v3Shell 四个层 chip 都是选中态（class="chip on"）',
  (shell.match(/class="chip on" data-layers="/g) || []).length === 4);
t('v3Shell 四个部位 chip 都在且默认选中',
  (shell.match(/class="chip on" data-buckets="/g) || []).length === 4);
t('v3Shell 图例含四层 + 底图 + 发动机',
  ['外部', '车体', '内部', '其它', '底图', '发动机'].every(k => shell.includes(k)));
t('v3Shell 没有 undefined / NaN', !/undefined|NaN/.test(shell));

/* ---- v3List：表格跟着筛选走 */
v3List();
const list = $('#v3d-list').innerHTML;
t('列表有完好件', list.includes('ex_armor_l_01_dmg'));
t('列表有仅损毁件并标注', list.includes('ex_lantern_dstr') && list.includes('仅损毁'));
t('列表有替身并标注', list.includes('ex_armor_l_03') && list.includes('替身'));
t('列表有发动机并标注', list.includes('engine_xray') && list.includes('发动机'));
t('列表不出未被筛掉的残骸（isVisible=false）', !list.includes('ex_armor_l_02_dstr'));
t('列表不出不可点选的粗块 @root', !list.includes('@root'));
t('行数统计写进 #v3d-count', ($('#v3d-count').textContent || '').includes('行 / 共'));
t('分层计数写进 #v3-layer-count', ($('#v3-layer-count').textContent || '').includes('显示'));
t('列表没有 undefined / NaN', !/undefined|NaN/.test(list));

/* ---- v3Panel：未选中 / 六种分支 */
v3Panel();
const p0 = $('#v3d-panel').innerHTML;
t('未选中面板显示当前分层', p0.includes('当前分层') && p0.includes('外部 3'));
t('未选中面板显示残骸统计', p0.includes('默认藏 1'));
t('未选中面板显示发动机说明', p0.includes('_xray 骨架里有 engine_xray'));
V3SEL = V3.submeshes[0]; v3Panel();
const p1 = $('#v3d-panel').innerHTML;
t('选中面板显示所属层 + 理由', p1.includes('所属层') && p1.includes('名字以 ex_ 开头'));
t('选中面板显示所属部位', p1.includes('所属部位') && p1.includes('车体'));
t('选中面板有装甲输入（data-g/data-n/data-f）',
  p1.includes('data-g="body_shields"') && p1.includes('data-f="quality"'));
t('选中面板标状态=完好', p1.includes('完好'));
V3SEL = V3.submeshes[2]; v3Panel();
t('仅损毁件面板标「仅损毁模型可用」', $('#v3d-panel').innerHTML.includes('仅损毁模型可用'));
V3SEL = V3.submeshes[3]; v3Panel();
t('替身面板标「完好外观」', $('#v3d-panel').innerHTML.includes('完好外观'));
V3SEL = V3.submeshes[4]; v3Panel();
t('无装甲粗块面板说明这里改不了', $('#v3d-panel').innerHTML.includes('没有可以在这里改的装甲值'));
V3SEL = V3.submeshes[5]; v3Panel();
const pe = $('#v3d-panel').innerHTML;
t('发动机面板有马力输入', pe.includes('data-eng="horsePowers"') && pe.includes('value="553.125"'));
t('发动机面板有 maxRPM 输入', pe.includes('data-eng="maxRPM"'));
t('发动机面板说明几何来自 _xray', pe.includes('来自 <b>_xray</b>'));
t('发动机面板没有 undefined / NaN', !/undefined|NaN/.test(pe));

console.log(bad === 0 ? '\n  UI 冒烟全部通过' : '\n  UI 冒烟失败 ' + bad + ' 项');
process.exit(bad === 0 ? 0 : 1);
'''


def extract_function(html, name):
    """从 index.html 里抠一个顶层 function 的源码（大括号计数，模板里的 ${} 是配对的）。"""
    i = html.index('function %s(' % name)
    j = html.index('{', i)
    depth, k = 0, j
    while k < len(html):
        c = html[k]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return html[i:k + 1]
        k += 1
    raise ValueError('抠不出 function %s' % name)


def extract_const(html, name):
    """从 index.html 里抠 `const NAME=...;` 那一段（取 `};` 和 `];` 里更早出现的那个）。"""
    i = html.index('const %s=' % name)
    ends = [j for j in (html.find('};', i), html.find('];', i)) if j > 0]
    if not ends:
        raise ValueError('抠不出 const %s' % name)
    return html[i:min(ends) + 2]


def box_payload():
    """造 3 个盒子当子块（各 8 顶点 / 12 三角），外加一句"射线从哪打"。
    盒子坐标是算好的，用来验 faceIndex → 子块 的映射和轮廓线范围。"""
    def cube(x0, x1, y0, y1, z0, z1, vbase):
        # 8 个顶点
        pts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
               (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        # 12 个三角（6 面 × 2），保证闭合、法线朝外
        faces = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6),
                 (0, 4, 5), (0, 5, 1), (3, 2, 6), (3, 6, 7),
                 (0, 3, 7), (0, 7, 4), (1, 5, 6), (1, 6, 2)]
        verts = [c for p in pts for c in p]
        idxs = [i + vbase for f in faces for i in f]
        return pts, verts, idxs
    verts, indices, subs = [], [], []
    boxes = [(-1.0, 0.0, 0.0, 1.0, -1.0, 1.0),      # 盒子 0：外部
             (1.0, 2.0, 0.0, 1.0, -1.0, 1.0),       # 盒子 1：内部
             (3.0, 4.0, 0.0, 1.0, -1.0, 1.0)]       # 盒子 2：其它
    at = 0
    for n, (x0, x1, y0, y1, z0, z1) in enumerate(boxes):
        vbase = len(verts) // 3
        pts, v, ix = cube(x0, x1, y0, y1, z0, z1, vbase)
        verts.extend(v)
        indices.extend(ix)
        subs.append({"name": "box%d" % n, "cn": "盒子%d" % n, "start": at,
                     "count": len(ix), "layer": ("outer", "inner", "other")[n],
                     "bucket": "hull", "role": "part", "state": "intact",
                     "source": "dmg", "armor": {"quality": 1.0}, "engine": False,
                     "standInFor": None, "onlyDestroyed": False, "hiddenByDefault": False,
                     "bbox": [[min(p[0] for p in pts), min(p[1] for p in pts), min(p[2] for p in pts)],
                              [max(p[0] for p in pts), max(p[1] for p in pts), max(p[2] for p in pts)]]})
        at += len(ix)
    return {"vertices": verts, "indices": indices, "submeshes": subs,
            "probe": [[-0.5, 0.0], [1.5, 0.0], [3.5, 0.0]]}


PROBE = r'''/* 无头验证 viewer3d.js 的纯逻辑（无 WebGL） */
globalThis.window = {};
globalThis.self = globalThis.window;
let bad = 0;
const t = (name, cond, extra) => {
  if (!cond) bad++;
  console.log('  %s %s%s', cond ? 'OK  ' : 'FAIL', name, extra === undefined ? '' : '   ' + extra);
};
const mod = await import('./viewer3d.mjs');
const api = globalThis.window.WT3D;
t('viewer3d.js 能 import（window.WT3D 已挂载）', !!api);
t('window.WT3D_READY = true', globalThis.window.WT3D_READY === true);

const need = ['mount','show','clear','resetView','selectSub','selectByName','zoomToSub',
  'setArmorQuality','setOpacity','setDestroyedVisible','setBodyVisible','setFilter',
  'applyVisibility','isVisible','visibleByRules','visibleCount','visibleIndices','stats',
  'qualityColor','info','submeshAtFace','pickFromHits','buildRangeEdges'];
const missing = need.filter(k => !api || typeof api[k] !== 'function');
t('页面要用的 ' + need.length + ' 个方法都在', missing.length === 0, missing.join(','));

/* ---- 装甲质量热力带 */
const rgb = q => { const n = mod.qualityColor(q); return [n >> 16 & 255, n >> 8 & 255, n & 255]; };
t('qualityColor(null) = 无部件灰', JSON.stringify(rgb(null)) === '[215,222,232]', rgb(null));
t('q=0.5 蓝', JSON.stringify(rgb(0.5)) === '[37,99,235]', rgb(0.5));
t('q=1.0 绿', JSON.stringify(rgb(1.0)) === '[22,163,74]', rgb(1.0));
t('q=2.0 红', JSON.stringify(rgb(2.0)) === '[220,38,38]', rgb(2.0));
t('q=9 夹到红', JSON.stringify(rgb(9)) === '[220,38,38]', rgb(9));

/* ---- 透明度常量（需求 4） */
t('默认透明度在 0.55~0.65（需求 4）',
  api.OPACITY_DEFAULT >= 0.55 && api.OPACITY_DEFAULT <= 0.65, api.OPACITY_DEFAULT);
t('hover/选中透明度 = 0.9', api.HILITE_OPACITY === 0.9, api.HILITE_OPACITY);
t('滑杆范围 0.2~1.0', api.OPACITY_MIN === 0.2 && api.OPACITY_MAX === 1.0,
  api.OPACITY_MIN + '~' + api.OPACITY_MAX);
t('setOpacity 会把 0.05 夹到 0.2', api.setOpacity(0.05) === 0.2, api.setOpacity(0.05));
t('setOpacity 会把 9 夹到 1.0', api.setOpacity(9) === 1.0, api.setOpacity(9));
api.setOpacity(api.OPACITY_DEFAULT);

/* ---- 四层顺序 */
t('四层顺序 = 外部/车体/内部/其它',
  JSON.stringify(api.LAYER_ORDER) === '["outer","hull","inner","other"]', api.LAYER_ORDER);
t('四部位顺序 = 车体/炮塔/炮盾/其它',
  JSON.stringify(api.BUCKET_ORDER) === '["hull","turret","mask","other"]', api.BUCKET_ORDER);

/* ---- 筛选规则 */
const opts = (over = {}) => Object.assign({
  opacity: 0.6, destroyed: false, onlyArmor: false, showBody: true, q: '',
  layers: { outer: true, hull: true, inner: true, other: true },
  buckets: { hull: true, turret: true, mask: true, other: true },
}, over);
const sub = (over = {}) => Object.assign({
  name: 'ex_armor_l_01_dmg', cn: '附加装甲', part: 'ex_armor_l_01_dm', group: 'body_shields',
  layer: 'outer', bucket: 'hull', role: 'part', state: 'intact', source: 'dmg',
  standInFor: null, engine: false, armor: { quality: 1.0 },
}, over);
const V = (s, o) => mod.visibleByRules(s, opts(o));

t('完好部件默认可见', V(sub()) === true);
t('残骸默认不显示', V(sub({ state: 'destroyed' })) === false);
t('勾「显示损毁部件」后残骸显示', V(sub({ state: 'destroyed' }), { destroyed: true }) === true);
t('显示残骸时完好替身让位', V(sub({ standInFor: 'x' }), { destroyed: true }) === false);
t('不显示残骸时完好替身可见', V(sub({ standInFor: 'x' })) === true);
t('关掉「外部」层就看不到外部件', V(sub(), { layers: { outer: false } }) === false);
t('关掉「车体」部位就看不到车体件', V(sub(), { buckets: { hull: false } }) === false);
t('「只显示有装甲的」挡掉没装甲的粗块', V(sub({ armor: null, role: 'body' }), { onlyArmor: true }) === false);
t('「只显示有装甲的」留下有装甲的', V(sub(), { onlyArmor: true }) === true);
t('「隐藏车体底图」只影响 role=body 且无替身的粗块',
  V(sub({ role: 'body', part: null, armor: null }), { showBody: false }) === false
  && V(sub({ role: 'body', standInFor: 'x' }), { showBody: false }) === true);
t('搜索命中部件名（区分大小写不敏感）', V(sub(), { q: 'EX_ARMOR_L_01' }) === true);
t('搜索命中中文注释', V(sub(), { q: '附加' }) === true);
t('搜索不命中就隐藏', V(sub(), { q: 'zzz-不存在' }) === false);
t('层过滤 + 搜索同时生效', V(sub(), { q: 'ex_armor', layers: { outer: false } }) === false);

console.log(bad === 0 ? '\n  纯函数全部通过' : '\n  失败 ' + bad + ' 项');
process.exit(bad === 0 ? 0 : 1);
'''


def find_node():
    """找 node 可执行文件：环境变量 → PATH → DSH 运行时目录。"""
    env = os.environ.get('WT_NODE') or os.environ.get('DSH_NODE')
    cands = []
    if env:
        cands.append(Path(env))
    w = shutil.which('node') or shutil.which('node.exe')
    if w:
        cands.append(Path(w))
    home = Path(os.environ.get('USERPROFILE') or Path.home())
    cands += sorted(home.glob('.dsh/dsh-runtimes/*/dependencies/node/bin/node.exe'))
    cands += [Path(r'C:\Program Files\nodejs\node.exe')]
    for c in cands:
        if c and c.is_file():
            return c
    return None


def script_blocks(html):
    """抠出 index.html 里所有内联 <script>（跳过 importmap）。返回 [(tag, code)]。"""
    out = []
    for m in re.finditer(r'<script([^>]*)>(.*?)</script>', html, re.S):
        attrs, code = m.group(1), m.group(2)
        if 'importmap' in attrs:
            continue
        if 'src=' in attrs:
            continue
        if not code.strip():
            continue
        out.append((attrs.strip() or 'inline', code))
    return out


def frontend_source_text():
    """把「index.html + web/js/** 全部脚本」拼成一份**前端源码文本**。

    壳化过渡期两套结构都支持：
      * B3 之前：逻辑全在 index.html 的内联脚本里 → 外置列表为空，文本就是 html；
      * B3 之后：index.html 只剩壳，函数/常量搬到 web/js/** → 拼在 html 后面一起扫。

    拼接顺序：先按 index.html 里 `<script src="/js/...">` 的出现顺序，
    其次按路径排序；同一文件只算一次。返回 (文本, 外置脚本路径列表)。
    """
    html = HTML.read_text(encoding='utf-8')
    js_dir = WEB / 'js'
    ordered, seen = [], set()

    def _key(path):
        # 规范化路径去重：'/js/x.js' 与 os.walk 出来的 'js\\x.js' 字符串不同，
        # 不归一化会把同一个文件拼两遍（UI 冒烟会重复声明 const）。
        try:
            return str(path.resolve()).lower()
        except Exception:
            return str(path).lower()

    if js_dir.is_dir():
        for m in re.finditer(r'<script[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']', html, re.I):
            src = m.group(1).strip().split('?')[0].split('#')[0]
            src = re.sub(r'^(?:\./|/)+', '', src)
            if not src.startswith('js/'):
                continue
            p = WEB / src
            if not p.is_file() or _key(p) in seen:
                continue
            seen.add(_key(p))
            ordered.append(p)
        rest = list(js_dir.rglob('*.js')) + list(js_dir.rglob('*.mjs'))
        for p in sorted(rest, key=lambda x: str(x).lower()):
            if not p.is_file() or _key(p) in seen:
                continue
            seen.add(_key(p))
            ordered.append(p)
    parts = [html]
    for p in ordered:
        parts.append('\n\n/* ===== %s ===== */\n' % p.relative_to(WEB).as_posix())
        parts.append(p.read_text(encoding='utf-8'))
    return '\n\n'.join(parts), ordered


def _new_tmp_dir():
    """找一个可写临时目录（运行环境可能不允许写系统 temp）。

    顺序：$WT_TMP / $WT_TMP_ROOM → Program/_selftest_tmp → 系统 TEMP/TMP → tempfile 默认。
    注意**不能直接用 tempfile.mkdtemp**：它用 os.mkdir(mode=0o700) 建目录，
    在某些受限环境（如 DSH 的 workspace-write 沙箱，靠能力 SID 的 ACL 授权）里，
    这种目录建出来自己都写不进去；这里改用默认权限建目录并做一次写探针。
    """
    import random
    cands = []
    for env in ('WT_TMP', 'WT_TMP_ROOM'):
        v = os.environ.get(env)
        if v:
            cands.append(Path(v))
    cands.append(ROOT / '_selftest_tmp')
    for env in ('TEMP', 'TMP'):
        v = os.environ.get(env)
        if v:
            cands.append(Path(v))
    cands.append(Path(tempfile.gettempdir()))
    tried = []
    for c in cands:
        try:
            c.mkdir(parents=True, exist_ok=True)
        except Exception:
            continue
        tried.append(str(c))
        for _ in range(5):
            d = c / ('wtjs-%d-%06d' % (os.getpid(), random.randrange(1000000)))
            try:
                os.makedirs(d)          # 默认权限；不用 mkdtemp（见 docstring）
            except FileExistsError:
                continue
            except Exception:
                break
            try:
                probe = d / '_probe'
                probe.write_text('ok', encoding='utf-8')
                probe.unlink()
                return d
            except Exception:
                shutil.rmtree(d, ignore_errors=True)
                break
    raise RuntimeError('找不到可写临时目录（可用环境变量 WT_TMP 指定；试过：%s）'
                       % ', '.join(tried) or '无')


def js_is_module(code):
    """粗略判断是 ESM（顶层 import/export）还是经典脚本，决定 node --check 的扩展名。"""
    return bool(re.search(r'^\s*(?:import|export)\s', code, re.M))


def main():
    quiet = '--quiet' in sys.argv
    node = find_node()
    print('node：%s' % (node or '没找到'))
    if node is None:
        print('%s 找不到 node。设 WT_NODE=<node.exe 路径> 后再跑。' % M_BAD)
        print('   找过：环境变量 WT_NODE / DSH_NODE、PATH、'
              '%USERPROFILE%\\.dsh\\dsh-runtimes\\*\\dependencies\\node\\bin\\node.exe、'
              'C:\\Program Files\\nodejs\\node.exe')
        return 1
    print('node 版本：%s' % subprocess.run([str(node), '--version'], capture_output=True,
                                          text=True, encoding='utf-8', errors='replace').stdout.strip())
    html = HTML.read_text(encoding='utf-8')          # 内联脚本语法检查用
    src_text, ext_files = frontend_source_text()     # 函数/常量/结构断言扫这份
    blocks = script_blocks(html)
    print('前端源码：index.html %d 字符 + 内联脚本 %d 段 + web/js 外置脚本 %d 个'
          '（合计 %d 字符）；vendor/viewer3d.js：1 个模块'
          % (len(html), len(blocks), len(ext_files), len(src_text)))

    tmp = _new_tmp_dir()
    bad = 0
    try:
        # ---- 1) 语法检查（内联脚本 + web/js/** 外置脚本 + vendor/viewer3d.js）
        targets = []
        for i, (attrs, code) in enumerate(blocks):
            f = tmp / ('inline%d.mjs' % i)
            f.write_text(code, encoding='utf-8')
            targets.append(f)
        for i, p in enumerate(ext_files):
            code = p.read_text(encoding='utf-8')
            suffix = '.mjs' if js_is_module(code) else '.js'
            f = tmp / ('ext%02d_%s%s' % (i, re.sub(r'[^A-Za-z0-9_.-]', '_', p.name), suffix))
            f.write_text(code, encoding='utf-8')
            targets.append(f)
        viewer = (WEB / 'vendor' / 'viewer3d.js').read_text(encoding='utf-8')
        vf = tmp / 'viewer3d-check.mjs'
        vf.write_text(viewer, encoding='utf-8')
        targets.append(vf)
        for f in targets:
            r = subprocess.run([str(node), '--check', str(f)], capture_output=True, text=True,
                               encoding='utf-8', errors='replace')
            ok = r.returncode == 0
            if not ok:
                bad += 1
            if not quiet or not ok:
                print('  %s node --check %s' % ('OK  ' if ok else 'FAIL', f.name))
            if not ok:
                print(r.stderr[-1200:])
        if bad == 0:
            print('  synt ok：%d 段内联脚本 + %d 个外置脚本 + vendor/viewer3d.js 全部通过 node --check'
                  % (len(blocks), len(ext_files)))

        # ---- 2) 纯函数（打桩 three.js，无 WebGL）
        (tmp / 'three-stub.mjs').write_text(THREE_STUB, encoding='utf-8')
        (tmp / 'orbit-stub.mjs').write_text(ORBIT_STUB, encoding='utf-8')
        (tmp / 'viewer3d.mjs').write_text(
            viewer.replace("from 'three'", "from './three-stub.mjs'")
                  .replace("from './OrbitControls.js'", "from './orbit-stub.mjs'"),
            encoding='utf-8')
        (tmp / 'probe.mjs').write_text(PROBE, encoding='utf-8')
        r = subprocess.run([str(node), str(tmp / 'probe.mjs')], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', cwd=str(tmp))
        out = (r.stdout or '') + (r.stderr or '')
        if not quiet:
            print('\n纯函数检查：')
        print(out.rstrip())
        if r.returncode != 0:
            bad += 1

        # ---- 3) 几何检查（真 three.js：射线点选映射 + 轮廓线只取这一段）
        three = WEB / 'vendor' / 'three.module.js'
        (tmp / 'viewer3d-real.mjs').write_text(
            viewer.replace("from 'three'", "from '%s'" % three.as_uri())
                  .replace("from './OrbitControls.js'", "from './orbit-stub.mjs'"),
            encoding='utf-8')
        payload = tmp / 'boxes.json'
        payload.write_text(json.dumps(box_payload()), encoding='utf-8')
        (tmp / 'geometry.mjs').write_text(GEOMETRY_PROBE, encoding='utf-8')
        r = subprocess.run([str(node), str(tmp / 'geometry.mjs'), str(three), str(payload)],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', cwd=str(tmp))
        gout = (r.stdout or '') + (r.stderr or '')
        if not quiet:
            print('\n几何检查（真 three.js %s）：' % three.name)
        print(gout.rstrip())
        if r.returncode != 0:
            bad += 1

        # ---- 4) UI 冒烟：把 3D 页的渲染函数抠出来，用假 DOM 跑一遍
        pieces = []
        for cname in ('LAYER_CN', 'BUCKET_CN', 'LAYER_LEGEND', 'V3OPT', 'ARMOR_TIPS'):
            try:
                pieces.append(extract_const(src_text, cname))
            except ValueError as e:
                print('  FAIL 抠 const 失败：%s' % e)
                bad += 1
        for fname in ('layerTag', 'v3Legend', 'v3Shell', 'v3Panel', 'bindV3PanelInputs',
                      'v3List', 'qColor', 'armorEff', 'matSelect'):
            try:
                pieces.append(extract_function(src_text, fname))
            except ValueError as e:
                print('  FAIL 抠函数失败：%s' % e)
                bad += 1
        src = '\n\n'.join(p for p in pieces if p)
        (tmp / 'ui_smoke.mjs').write_text(UI_SMOKE.replace('/*__EXTRACTED__*/', src),
                                          encoding='utf-8')
        r = subprocess.run([str(node), str(tmp / 'ui_smoke.mjs')], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', cwd=str(tmp))
        uout = (r.stdout or '') + (r.stderr or '')
        if not quiet:
            print('\nUI 冒烟（真源码 + 假 DOM，%d 个函数）：' % len(pieces))
        print(uout.rstrip())
        if r.returncode != 0:
            bad += 1

        # ---- 5) UI 结构（页面里该有的控件都得在，防手滑删掉）
        ui = [
            ('第三页签按钮', 'data-t="mesh"'),
            ('筛选栏容器', 'class="v3d-filters"'),
            ('层 四选（外部/车体/内部/其它）', "['outer','hull','inner','other'].map(k=>chip('layers'"),
            ('部位 四选（车体/炮塔/炮盾/其它）', "['hull','turret','mask','other'].map(k=>chip('buckets'"),
            ('搜索框', 'id="v3-q"'),
            ('只显示有装甲的', 'id="v3-onlyarmor"'),
            ('显示损毁部件开关', 'id="v3-dstr"'),
            ('X 光内部模块开关', 'id="v3-xray"'),
            ('透明度滑杆 0.2~1.0', 'id="v3-op" min="0.2" max="1"'),
            ('透明度百分数', 'id="v3-opv"'),
            ('重置视角按钮', 'id="v3-reset"'),
            ('隐藏车体底图按钮', 'id="v3-body"'),
            ('缩放到选中按钮', 'id="v3-fit"'),
            ('四层图例', 'v3-legend'),
            ('图例：外部', '外部/附加装甲 · 半透明可穿透'),
            ('图例：内部', '内部装甲/内部模块 · 压暗深色'),
            ('图例：车体底图', '外观模型粗块 26% 灰蓝'),
            ('图例：发动机', '橙色（来自 _xray 模型）'),
            ('面板：所属层', '所属层'),
            ('面板：所属部位', '所属部位'),
            ('面板：仅损毁模型可用', '仅损毁模型可用'),
            ('面板：发动机马力输入', 'data-eng="horsePowers"'),
            ('列表：残骸标记', '仅损毁'),
            ('列表：替身标记', '替身'),
            ('渲染：选中轮廓色', 'COL_OUTLINE_SEL = 0xff3b30'),
            ('渲染：hover 青蓝', 'COL_HOVER = 0x0ea5e9'),
            ('渲染：选中闪烁 0.3s', 'BLINK_MS = 300'),
            ('渲染：EdgesGeometry 轮廓', 'new THREE.EdgesGeometry'),
            ('按钮 focus-visible', 'button:focus-visible'),
        ]
        miss = [(n, s) for n, s in ui if s not in src_text and s not in viewer]
        for n, s in ui:
            if not quiet:
                print('  %s %s' % ('OK  ' if (n, s) not in miss else 'FAIL', n))
        if miss:
            print('  缺：' + ', '.join(n for n, _ in miss))
            bad += 1
        print('  UI 结构：%d 项，缺 %d 项' % (len(ui), len(miss)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('\n%s %s' % (M_OK if bad == 0 else M_BAD, '全部通过' if bad == 0 else '%d 项失败' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
