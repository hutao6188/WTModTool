# -*- coding: utf-8 -*-
"""验「装甲页按部位分组」：把 index.html 里的 renderArmor 及其依赖抠出来，
用真 /api/tank 数据 + 假 DOM 在 node 里跑一遍，断言分组/组默认值/筛选 chips。"""
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from selftest_js import find_node, extract_function, extract_const, HTML

UNIT = sys.argv[1] if len(sys.argv) > 1 else 'germ_pzkpfw_vi_ausf_b_tiger_iih'
API = 'http://127.0.0.1:8850/api/tank/' + UNIT


def grab(html):
    pieces = []
    for c in ('KIND_ORDER', 'KIND_SHORT', 'KIND_NOTE', 'NOISE_PREFIXES', 'V3OPT'):
        try:
            pieces.append(extract_const(html, c))
        except ValueError as e:
            print('  ! 抠 const 失败：%s' % e)
    try:
        i = html.index('let HAS_TURRET_GROUP=')
        j = html.index(';', i)
        pieces.append(html[i:j + 1])
    except ValueError:
        pass
    for f in ('isNoisePart', 'cnPart', 'armorPartRow', 'kindOfArmorPart', 'kindOfSub',
              'kindsFromLayersBuckets', 'pushKinds', 'armorGroupRow', 'treeHtml',
              'renderArmor'):
        try:
            pieces.append(extract_function(html, f))
        except ValueError as e:
            print('  ! 抠 function 失败：%s' % e)
    return '\n\n'.join(p for p in pieces if p)


HARNESS = r'''
/* ---- 假 DOM：只要 innerHTML 能落住、querySelector 能返回壳子 ---- */
const ROOT = { innerHTML: '', classList: { add(){}, remove(){}, toggle(){} } };
const SHELL = () => ({
  innerHTML: '', textContent: '', value: '', dataset: {},
  classList: { add(){}, remove(){}, toggle(){} },
  onclick: null, onchange: null, scrollIntoView(){},
  addEventListener(){}, setAttribute(){},
});
globalThis.window = { WT3D: null };
const $ = s => (s === '#tabbox' ? ROOT : SHELL());
const $$ = () => [];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const num = v => (v === null || v === undefined || v === '') ? '' : v;
const cssq = s => String(s).replace(/["\\]/g, '\\$&');
const toast = () => {};
const batchDialog = () => {};
const ALERT_ARMOR = '';
const WANTPART = null;
const curUnit = 'x';
const tab = 'armor';
let OPT = { skipNonArmor: true, hideInternal: true, groupDefaults: false, field: '装甲质量' };
let A = null;
/*__EXTRACTED__*/

const fs = require('node:fs');
A = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
let bad = 0;
const t = (name, cond, extra) => {
  if (!cond) bad++;
  console.log('  ' + (cond ? 'OK  ' : 'FAIL') + ' ' + name + (extra === undefined ? '' : '   ' + extra));
};

renderArmor();
const html = ROOT.innerHTML;
/* 非装甲件前缀（要和 index.html 的 NOISE_PREFIXES 一致） */
const NOISE = ['track_', 'wheel_', 'gun_barrel', 'decor_'];
const noise = n => NOISE.some(p => String(n).toLowerCase().startsWith(p));


/* 1) 六个部位 chips 都在，且默认全亮 */
const kinds = ['hull', 'turret', 'mask', 'shield', 'inner', 'other'];
t('部位 chips 6 个（车体/炮塔/炮盾/附加/内部/其它）',
  kinds.every(k => html.includes('data-kind="' + k + '"')),
  kinds.filter(k => !html.includes('data-kind="' + k + '"')).join(','));
t('chips 默认全亮', (html.match(/class="chip on" data-kind=/g) || []).length === 6,
  (html.match(/class="chip on" data-kind=/g) || []).length);

/* 2) 按部位分组：每个出现的部位一个可折叠小节 */
const secs = (html.match(/<details class="armor-sec" data-kind="/g) || []).length;
t('部位小节（可折叠）≥3', secs >= 3, secs);

/* 3) 每个组一个 agrp 小节，标题行带组默认值输入框 */
const grps = (html.match(/class="agrp" data-group="/g) || []).length;
t('组小节 ≥5', grps >= 5, grps);
t('组默认值：厚度输入框', html.includes('data-gg="body_shields" data-f="thickness"'));
t('组默认值：质量输入框', html.includes('data-gg="body_shields" data-f="quality"'));
t('组默认值：材质输入框', html.includes('data-gg="body_shields" data-f="class"'));
const flat = html.replace(/\s+/g, ' ');
/* 组默认值的输入框必须带出该组节点上的真值（按 A.groups 里声明的 defaults 逐组验） */
const ggOk = (g, f, v) => new RegExp('data-gg="' + g + '" data-f="' + f +
  '" value="' + String(v == null ? '' : v) + '" data-orig="' + String(v == null ? '' : v) + '"').test(flat);
let gbad = [];
/* 只验「真的渲染出来了」的组：全部部件被过滤掉的组本来就不该出现 */
const shownGroups = new Set(A.parts
  .filter(p => !(OPT.hideInternal && p.internal) && !(OPT.skipNonArmor && noise(p.name)))
  .map(p => p.group));
for (const g of (A.groups || [])) {
  if (!shownGroups.has(g.group)) continue;
  const d = g.defaults || {};
  if (!ggOk(g.group, 'thickness', d.armorThickness)) gbad.push(g.group + '/thickness');
  if (!ggOk(g.group, 'quality', d.armorQuality)) gbad.push(g.group + '/quality');
  if (!ggOk(g.group, 'class', d.armorClass)) gbad.push(g.group + '/class');
}
t('每个渲染出来的组都把组默认值带出来了（厚度/质量/材质）', gbad.length === 0,
  gbad.length ? gbad.slice(0, 6).join(',') + (gbad.length > 6 ? ' …' : '') : '');
{
  const hull = (A.groups || []).find(g => g.group === 'hull');
  const empty = !hull || hull.defaults.armorThickness == null;
  const hullShown = /data-gg="hull"/.test(flat);
  t('组节点没有默认值时输入框留空（hull 组）',
    !empty || !hullShown || /data-gg="hull" data-f="thickness" value="" data-orig=""/.test(flat),
    empty ? (hullShown ? '' : '（hull 组没渲染）') : '（这台车 hull 组自带默认值）');
}

/* 4) 部件行数 = 过滤后的部件数 */
const rows = (html.match(/<tr data-row="/g) || []).length;
const want = A.parts.filter(p => !(OPT.hideInternal && p.internal) && !(OPT.skipNonArmor && noise(p.name))).length;
t('部件行数对得上', rows === want, rows + ' vs ' + want);
{
  const ex = A.parts.filter(p => p.name.toLowerCase().startsWith('ex_armor_'));
  t('ex_armor_* 不被当成非装甲件排除', ex.length === 0 || rows > ex.length,
    ex.length ? '' : '（这台车没有 ex_armor_*）');
}

/* 5) 附加装甲单独成组并标注 */
const hasShield = A.parts.some(p => kindOfArmorPart(p) === 'shield');
t('有附加装甲时标注「附加/外部装甲」',
  !hasShield || html.includes('附加/外部装甲'), hasShield ? '' : '（这台车没有附加装甲）');
t('body_shields 落在附加小节里',
  !A.parts.some(p => p.group === 'body_shields') ||
  /<details class="armor-sec" data-kind="shield"[\s\S]*?data-group="body_shields"/.test(html));
t('ex_armor_* 归到附加',
  A.parts.filter(p => p.name.toLowerCase().startsWith('ex_armor'))
    .every(p => kindOfArmorPart(p) === 'shield'));

/* 6) 内部 / 车体 / 炮塔 / 炮盾 分类正确 */
const parts = A.parts;
const plain = (p, grp) => p.group === grp
  && !p.name.toLowerCase().startsWith('ex_')
  && !p.name.toLowerCase().includes('turret')
  && !p.name.toLowerCase().includes('mask');
t('hull 组 → 车体（除名字带 turret 的、以及 ex_* 附加件）',
  parts.filter(p => plain(p, 'hull')).every(p => kindOfArmorPart(p) === 'hull'));
t('hull 组里名字带 turret 的块：有 turret 组→炮塔，没有→车体（和 3D 一致）',
  parts.filter(p => p.group === 'hull' && p.name.toLowerCase().includes('turret'))
    .every(p => kindOfArmorPart(p) === (HAS_TURRET_GROUP ? 'turret' : 'hull')),
  'HAS_TURRET_GROUP=' + HAS_TURRET_GROUP);
t('turret 组 → 炮塔', parts.filter(p => plain(p, 'turret') && !HAS_TURRET_GROUP ? false : p.group === 'turret' && plain(p, 'turret')).every(p => kindOfArmorPart(p) === 'turret'));
t('mask 组 → 炮盾', parts.filter(p => plain(p, 'mask')).every(p => kindOfArmorPart(p) === 'mask'));
t('没有 turret 组时 hull 组里的 turret_* 归车体（固定战斗室，和 3D 一致）',
  HAS_TURRET_GROUP || parts.filter(p => p.group === 'hull'
    && p.name.toLowerCase().includes('turret'))
    .every(p => kindOfArmorPart(p) === 'hull'));
t('ammo 组 → 内部', parts.filter(p => p.group === 'ammo').every(p => kindOfArmorPart(p) === 'inner'));
t('有 body_shields 组就全部归附加',
  parts.filter(p => p.group === 'body_shields').every(p => kindOfArmorPart(p) === 'shield'));

/* 7) 3D 联动：关掉某个部位 → 3D 那边 kinds 变 false；3D 粗筛也能反推 */
let pushed = null;
window.WT3D = { setFilter(p) { pushed = p; } };
V3OPT.kinds.hull = false; pushKinds();
t('pushKinds 推到 3D', pushed && pushed.kinds && pushed.kinds.hull === false);
V3OPT.layers.outer = false; kindsFromLayersBuckets();
t('3D 关「外部层」→ kinds.shield=false', V3OPT.kinds.shield === false);
V3OPT.layers.outer = true; V3OPT.buckets.turret = false; kindsFromLayersBuckets();
t('3D 关「炮塔」→ kinds.turret=false', V3OPT.kinds.turret === false);
t('kindOfSub：外部层 → 附加', kindOfSub({ layer: 'outer' }) === 'shield');
t('kindOfSub：内部层 → 内部', kindOfSub({ layer: 'inner' }) === 'inner');
t('kindOfSub：车体层+炮盾桶 → 炮盾', kindOfSub({ layer: 'hull', bucket: 'mask' }) === 'mask');
t('kindOfSub：其它层 → 其它', kindOfSub({ layer: 'other', bucket: 'hull' }) === 'other');

/* 8) 关掉一个部位后重渲染：该小节消失，其余还在 */
V3OPT.kinds = { hull: true, turret: true, mask: true, shield: true, inner: true, other: true };
V3OPT.kinds.shield = false;
renderArmor();
const h2 = ROOT.innerHTML;
t('关掉「附加」后 shield 小节消失',
  !/<details class="armor-sec" data-kind="shield"/.test(h2));
t('关掉「附加」后车体小节还在', /<details class="armor-sec" data-kind="hull"/.test(h2));
t('chips 反映关闭状态', /class="chip " data-kind="shield"/.test(h2));
V3OPT.kinds.shield = true;
renderArmor();

/* 9) 没有 undefined / NaN 漏进 HTML */
const h3 = ROOT.innerHTML;
t('没有 undefined / NaN', !/undefined|NaN/.test(h3));

if (bad) { console.error(bad + ' 项失败'); process.exit(1); }
console.log('  装甲页分组检查全部通过');
'''


def main():
    node = find_node()
    if node is None:
        print('找不到 node')
        return 1
    html = HTML.read_text(encoding='utf-8')
    with urllib.request.urlopen(API, timeout=180) as r:
        payload = r.read().decode('utf-8')
    src = HARNESS.replace('/*__EXTRACTED__*/', grab(html))
    tmp = Path(tempfile.mkdtemp(prefix='wtarmor-'))
    try:
        (tmp / 'h.cjs').write_text(src, encoding='utf-8')
        (tmp / 'tank.json').write_text(payload, encoding='utf-8')
        r = subprocess.run([str(node), str(tmp / 'h.cjs'), str(tmp / 'tank.json')],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', cwd=str(tmp))
        print(((r.stdout or '') + (r.stderr or '')).rstrip())
        return r.returncode
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
