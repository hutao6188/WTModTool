/* ============================================================================
 * WT 改模工具 · 共享工具（装甲/舰船/飞机/3D 跨页共用）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里紧跟 legacy/03 之后、所有 pages 之前（shared-classic 层）
 *   <script src="/js/shared-classic/armor-utils.js?v=3.9.6.2.dev"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore shared-classic。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* 问题 8：部件在 3D 里看不看得见 —— 服务端比对过模型节点名后给的 in3d 标记。
 * true=有独立网格；false=伤害模型里有条目但 3D 没有几何（游戏数据本身，3D 预览里不显示）；
 * null/undefined=没检测出来（不瞎标）。坦克装甲页 / 飞机部件页共用这一个标签。 */
function part3dTag(p){
  if(p.in3d===true){
    const src=(p.in3dWhere||[]).join('/');
    return p.in3dMatch==='family'
      ? `<span class="tag ok" title="3D 模型里有这个部件，但两边名字不同，按「名称族 + 序号」匹配到了：${esc(src)}">3D 可见*</span>`
      : `<span class="tag ok" title="3D 模型里有这个部件的独立网格${src?'（'+esc(src)+'）':''}">3D 可见</span>`;
  }
  if(p.in3d===false)
    return `<span class="tag bad" title="伤害模型（DamageParts）里有这条记录，但 3D 模型里没有它的独立网格 → 3D 预览里看不到它。这是游戏数据本身如此，不是工具漏画。">无独立模型</span>`;
  return `<span class="tag" title="未能解出该机 3D 模型节点名，无法判断（不影响改数值）">未检测</span>`;
}

/* 装甲页：把一个 DamageParts 部件归到 6 个部位之一（规则与 meshsrv.classify_layer 对齐）。
 * 容器里的部件 name 带前缀（submodule/ex_armor_01_dm）→ 必须用叶子名归类，
 * 否则以 submodule 开头的附加装甲件会被误判成「内部件」而默认隐藏。 */
function kindOfArmorPart(p){
  const g=String(p.group||'').toLowerCase();
  const n=String(p.leaf||p.name||'').toLowerCase();
  if(g==='body_shields'||n.startsWith('ex_')) return 'shield';
  if(g==='inner_armor'||n.startsWith('inner_armor')||n.startsWith('composite_armor')
     ||n.startsWith('submodule')||p.internal) return 'inner';
  if(n.startsWith('gun_mask')||g==='mask'||g.startsWith('mask')) return 'mask';
  if(g.startsWith('turret')||n.includes('turret'))
    return (g.startsWith('turret')||HAS_TURRET_GROUP)?'turret':'hull';
  if(g.startsWith('hull')||n.startsWith('body_')||n.startsWith('superstructure_')
     ||n.startsWith('gun_trunnion')) return 'hull';
  return 'other';
}

/* 3D 视图：把一个子块归到同一个 6 部位（layer / bucket 都是服务端算好的） */
function kindOfSub(s){
  const L=s.layer||'other';
  if(L==='outer') return 'shield';
  if(L==='inner') return 'inner';
  if(L==='hull'){
    const b=s.bucket||'other';
    return (b==='hull'||b==='turret'||b==='mask')?b:'other';
  }
  return 'other';
}

/* 3D 的「层 / 部位」粗筛 → 反推 6 部位，保证两处状态同步 */
function kindsFromLayersBuckets(){
  const L=V3OPT.layers||{}, B=V3OPT.buckets||{}, K=V3OPT.kinds;
  K.hull=!!(L.hull&&B.hull); K.turret=!!(L.hull&&B.turret); K.mask=!!(L.hull&&B.mask);
  K.shield=!!L.outer; K.inner=!!L.inner; K.other=!!(L.other&&B.other);
  return K;
}

function sortParts(parts){
  return parts.slice().sort((a,b)=>partWeight(b)-partWeight(a));
}

/* 有效抗穿预览（④）：坦克 = 标称厚度 × 装甲质量（角度修正另算，这里按正视估算） */
function armorEff(p){
  const th=p.thickness, q=p.quality;
  if(th==null||q==null) return '—';
  const v=th*q;
  return (Math.round(v*10)/10)+' mm';
}

const cssq=s=>String(s).replace(/["\\]/g,'\\$&');

function bindAirInputs(){
  $$('#tabbox input').forEach(inp=>inp.addEventListener('input',()=>
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig)));
}
