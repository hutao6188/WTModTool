export /* ============================================================================
 * WT 改模工具 · 装甲页（B4 逐页迁移，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用页面渲染函数，
 *   所以页面函数必须保持经典脚本语义：顶层 function 声明天然进 window，
 *   全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03（在已有 pages/* 之后）：
 *   <script src="/js/pages/armor.js?v=3.9.9"></script>
 * 维护：本文件只做逐字符搬运，**不要在这里顺手重构**；改逻辑请另开提交。
 *      迁回/回滚：python B4-migrate.py restore armor（team/work/wtmodtool/refactor2）。
 * ========================================================================== */

/* 以下函数自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

function cnPart(n){
  const s=String(n||'').toLowerCase();
  const rules=[
    [/^body_front/, '车体首下'], [/^superstructure_front/, '车体首上'],
    [/^superstructure_side/, '车体上段侧面'], [/^superstructure_back/, '车体上段后面'],
    [/^body_side/, '车体侧面'], [/^body_back/, '车体后面'],
    [/^body_top/, '车体顶部'], [/^body_bottom/, '车体底部'],
    [/^body_shield/, '车体侧裙板'],
    [/^turret_0*1_front/, '炮塔正面 I'], [/^turret_0*2_front/, '炮塔正面 II'],
    [/^turret_0*1_back/, '炮塔后面 I'], [/^turret_0*2_back/, '炮塔后面 II'],
    [/^turret_0*2_side/, '炮塔侧面 II'], [/^turret_side/, '炮塔侧面'],
    [/^turret_back/, '炮塔后面'], [/^turret_top|^turret_03_top/, '炮塔顶部'],
    [/^turret_bottom/, '炮塔底部'], [/^turret_commander/, '车长指挥塔'],
    [/^gun_mask_0*2|^gun_mask/, '炮盾（脸）'], [/^gun_barrel_armor/, '炮管护套'],
    [/^gun_trunnion/, '炮耳轴'], [/^gun_barrel/, '炮管'],
    [/breech/, '炮闩'], [/^gun_/, '火炮部件'],
    [/^ex_armor/, '附加装甲'], [/^ex_decor/, '外部装饰件'],
    [/^track/, '履带'], [/^wheel/, '负重轮'],
    [/^suspension|^spring/, '悬挂'], [/^fuel_tank/, '油箱'],
    [/^ammo/, '弹药架'], [/^engine/, '发动机部件'], [/^transmission/, '传动装置'],
    [/^crew/, '乘员舱'], [/^armor/, '装甲'], [/^hull/, '车体主结构'],
    [/^decor/, '装饰件'], [/^antenna/, '天线'], [/machinegun|^mg_/, '机枪'],
  ];
  for(const r of rules){ if(r[0].test(s)) return r[1]; }
  return '';
}

const ARMOR_LIMIT=window.__armorLimit||(window.__armorLimit={});
export function armorPartRow(p){
  const inh=p.inherited||{};
  // 中文名优先用服务端给的（wtlib.part_cn，和 3D 面板同一张表），老数据退回本地 cnPart。
  // 容器里的部件 name 带前缀（submodule/ex_armor_01_dm）→ 用叶子名查中文名。
  const cn=p.cn||cnPart(p.leaf||p.name);
  // 值的来源：own 自带 / group 继承组 / top 继承 DamageParts 顶层（P1-1 三级继承）
  const from=(p.inheritedFrom||{});
  const fromTop=['thickness','quality','class','hp','ke','ce','keEra','ceEra','max']
      .some(k=>from[k]==='top');
  const fromGroup=['thickness','quality','class','hp','ke','ce','keEra','ceEra','max']
      .some(k=>from[k]==='group'||from[k]==='container');
  const eff=armorEff(p);
  const where=p.where||'';
  // 问题 8：这个部件在 3D 里到底看不看得见（服务端解模型节点名得出，不是瞎猜）
  const d3=part3dTag(p);
  // 旧服务端（还没重启）没有 in3d/where 字段 → 整列不显示，避免一列「未检测」误导
  const meta=HAS_PART3D?`<td class="hint" title="该部件在车上哪个位置（按部件名/分组推断）">${esc(where||'—')}</td><td>${d3}</td>`:'';
  return `<tr data-row="${esc(p.group)}|${esc(p.name)}" data-part="${esc(p.name)}">
    <td class="pname"><span class="g">${esc(p.group)}/</span>${esc(p.name)}
      ${cn?`<span class="cn">（${esc(cn)}）</span>`:''}
      ${fromGroup?'<span class="tag" title="这个部件的厚度/质量/材质没有自己写值，继承所在组">继承组值</span>':''}
      ${fromTop?'<span class="tag" title="这个部件继承的是 DamageParts 顶层的默认值（老车只写顶层 armorClass/hp）">继承顶层</span>':''}
      ${p.container?'<span class="tag" title="在容器组里（如 chassis/submodule），按完整路径写回">容器件</span>':''}
      ${p.nonArmor?'<span class="tag bad">非装甲</span>':''}
      ${p.internal?'<span class="tag bad">内部件</span>':''}</td>
    <td><input data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="thickness" data-link="armor|${esc(p.group)}|${esc(p.name)}|thickness"
        value="${num(p.thickness)}" data-orig="${num(p.thickness)}" title="${esc(ARMOR_TIPS.armorThickness)}"></td>
    <td><input style="width:78px;border-color:var(--color-status-warning-bg)" data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="quality" data-link="armor|${esc(p.group)}|${esc(p.name)}|quality"
        value="${num(p.quality)}" data-orig="${num(p.quality)}" title="${esc(ARMOR_TIPS.armorQuality)}"></td>
    <td>${matSelect(`data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="class" data-orig="${esc(p.class==null?'':p.class)}" title="${esc(ARMOR_TIPS.armorClass)}"`, p.class)}</td>
    <td><input data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="hp" data-link="armor|${esc(p.group)}|${esc(p.name)}|hp"
        value="${num(p.hp)}" data-orig="${num(p.hp)}" title="${esc(ARMOR_TIPS.hp)}"></td>
    <td class="hint" title="${esc(ARMOR_TIPS.armorEffectiveThicknessMax)}">${esc(num(p.max))}</td>
    <td class="hint">${esc(p.zoneLabel)}</td>
    ${meta}
    <td class="hint eff" data-eff="${esc(p.group)}|${esc(p.name)}" title="有效抗穿 ≈ 标称厚度 × 装甲质量（未含角度修正）">${eff}</td></tr>`;
}

export function isNoisePart(name){
  const n=String(name||'').toLowerCase();
  return NOISE_PREFIXES.some(p=>n.startsWith(p));
}

export /* 把 6 部位状态推给 3D 视图（3D 还没加载好就静默跳过） */
function pushKinds(){
  const t=window.WT3D;
  if(t&&t.setFilter) t.setFilter({kinds:V3OPT.kinds});
}

export /* 部件「权重」= 装甲质量(无则 1) × 厚度(无则 0)。列表按权重降序：主装甲带/正面板/炮盾排前，
 * 内部小件排后。坦克/舰船共用。 */
function partWeight(p){
  const th=p.thickness==null?0:p.thickness;
  const q=p.quality==null?1:p.quality;
  return q*th;
}

export /* 一个 DamageParts 组 = 一个可折叠小节。
 * g.defaults = 组默认（组自身 > DamageParts 顶层，P1-1 三级继承）；
 * g.own      = 组节点**自己的**字段（编辑框只认它，避免把继承值写进组节点）；
 * g.topDefaults = DamageParts 顶层默认，用来标注「这个值是继承来的」。 */
function armorGroupRow(g, kind, parts){
  const gd=g.defaults||{};
  const go=(g.own&&typeof g.own==='object')?g.own:gd;      // 老服务端没有 own → 退回 defaults
  const topD=g.topDefaults||{};
  const gsum=[`厚度 ${gd.armorThickness!=null?num(gd.armorThickness)+' mm':'—'}`,
              `质量 ${gd.armorQuality!=null?num(gd.armorQuality):'—'}`,
              `生命值 ${gd.hp!=null?num(gd.hp):'—'}`,
              `材质 ${gd.armorClass!=null?gd.armorClass:'—'}`].join(' · ');
  // 哪些值其实是 DamageParts 顶层给的（组节点自己没写）
  const fromTop=[['armorThickness','厚度'],['armorQuality','质量'],['hp','生命值'],['armorClass','材质']]
      .filter(([k])=>!(k in go)&&(k in topD)).map(([k,cn])=>`${cn} ${topD[k]}`);
  const bad=[];
  if(g.internal||kind==='inner') bad.push('<span class="tag bad">内部件</span>');
  if(kind==='shield') bad.push('<span class="tag q">附加/外部装甲</span>');
  if(g.withArmor) bad.push(`<span class="tag ok">${g.withArmor} 件自带值</span>`);
  const gg=(f,v,ph,wide,tip)=>`<input ${wide?'class="wide"':''} ${tip?`title="${esc(tip)}"`:''} data-gg="${esc(g.group)}" data-f="${f}" value="${v==null?'':esc(num(v))}" data-orig="${v==null?'':esc(num(v))}" placeholder="${esc(ph)}">`;
  const gc=(f,v)=>matSelect(`data-gg="${esc(g.group)}" data-f="${f}" data-orig="${esc(v==null?'':v)}" title="${esc(ARMOR_TIPS.armorClass)}"`, v);
  const inh=parts.filter(p=>p.inherited&&(p.inherited.thickness||p.inherited.quality)).length;
  const isEra=/^era_/i.test(g.group||'');
  const eraCb=isEra?`<label class="era-cb" title="勾选加入批量 ERA KE/CE 调整"><input type="checkbox" data-era-g="${esc(g.group)}" ${BATCH_ERA.has(g.group)?'checked':''}>批量</label>`:'';
  return `<div class="agrp" data-group="${esc(g.group)}">
    <div class="agrp-head"><b class="mono">${esc(g.group)}</b>
      <span class="tag">${parts.length} 件</span>${bad.join('')}${eraCb}
      <span class="sp"></span>
      <span class="hint">组默认值（子件没写自己的值就继承它）</span></div>
    <div class="agrp-def">
      <label title="${esc(ARMOR_TIPS.armorThickness)}">标称厚度 ${gg('thickness',go.armorThickness,'继承',false,ARMOR_TIPS.armorThickness)}</label>
      <label title="${esc(ARMOR_TIPS.armorQuality)}">装甲质量 ★ ${gg('quality',go.armorQuality,'继承',false,ARMOR_TIPS.armorQuality)}</label>
      <label title="${esc(ARMOR_TIPS.armorClass)}">装甲材质 ${gc('class',go.armorClass)}</label>
      <label title="${esc(ARMOR_TIPS.hp)}">生命值 hp ${gg('hp',go.hp,'继承',false,ARMOR_TIPS.hp)}</label>
      <label title="${esc(ARMOR_TIPS.genericArmorQuality)}">KE 系数 ${gg('ke',go.genericArmorQuality,'继承',false,ARMOR_TIPS.genericArmorQuality)}</label>
      <label title="${esc(ARMOR_TIPS.cumulativeArmorQuality)}">CE 系数 ${gg('ce',go.cumulativeArmorQuality,'继承',false,ARMOR_TIPS.cumulativeArmorQuality)}</label>
      <label title="${esc(ARMOR_TIPS.kineticProtectionEquivalent)}">爆反 KE mm ${gg('keEra',go.kineticProtectionEquivalent,'继承',false,ARMOR_TIPS.kineticProtectionEquivalent)}</label>
      <label title="${esc(ARMOR_TIPS.cumulativeProtectionEquivalent)}">爆反 CE mm ${gg('ceEra',go.cumulativeProtectionEquivalent,'继承',false,ARMOR_TIPS.cumulativeProtectionEquivalent)}</label>
      <span class="hint">组默认值：${esc(gsum)}${fromTop.length?`　·　<b title="组节点没有这些字段，值来自 DamageParts 顶层的默认值（老车只写顶层 armorClass/hp）">继承顶层：${esc(fromTop.join('、'))}</b>`:''}${inh?`　·　${inh} 件正在继承`:''}　·　<span title="有效抗穿 ≈ 标称厚度 × 装甲质量（未含角度修正）">有效抗穿 ≈ ${armorEff({thickness:gd.armorThickness,quality:gd.armorQuality})}</span></span></div>
    <div class="agrp-body"><table>
      <thead><tr><th>部件名</th><th title="${esc(ARMOR_TIPS.armorThickness)}">标称厚度</th><th title="${esc(ARMOR_TIPS.armorQuality)}">装甲质量 ★</th><th title="${esc(ARMOR_TIPS.armorClass)}">装甲材质</th>
        <th title="${esc(ARMOR_TIPS.hp)}">生命值 hp</th>
        <th title="${esc(ARMOR_TIPS.armorEffectiveThicknessMax)}">有效上限</th><th>所属部位</th>
        ${HAS_PART3D?`<th title="该部件在车上哪个位置（按部件名/分组推断）">位置</th>
        <th title="3D 预览里能不能看到这个部件：3D 可见 = 有独立网格；无独立模型 = 伤害模型里有记录但 3D 没有几何（游戏数据如此）">3D</th>`:''}
        <th title="有效抗穿 ≈ 标称厚度 × 装甲质量（未含角度修正）">有效抗穿</th></tr></thead>
      <tbody>${(()=>{const _all=sortParts(parts);const _lim=ARMOR_LIMIT[g.group]||80;const _vis=_all.slice(0,_lim);
        let _h=_vis.map(armorPartRow).join('');
        if(_all.length>_lim) _h+=`<tr><td colspan="12"><button class="sm ghost" data-armor-more="${esc(g.group)}">加载更多（剩余 ${_all.length-_lim} 件，已显示 ${_lim}/${_all.length}）</button></td></tr>`;
        return _h;})()}</tbody></table></div>
  </div>`;
}

export /* 按部位的目录（给「部件树」跳转用） */
function treeHtml(sec, gorder, kindCount){
  const out=[];
  KIND_ORDER.forEach(k=>{
    const gs=sec[k]; if(!gs) return;
    out.push(`<div class="tb">${esc(KIND_SHORT[k])}　<span class="hint">${kindCount[k]} 件</span></div>`);
    gorder.filter(g=>gs[g]).forEach(g=>{
      out.push(`<div class="tg">${esc(g)} <span class="tag">${gs[g].length} 件</span></div>`);
      out.push(sortParts(gs[g]).map(p=>`<div class="ti" data-jump="${esc(p.group)}|${esc(p.name)}">${esc(p.name)}
        <span class="hint">${p.thickness??'—'}mm / Q${p.quality??'—'}</span></div>`).join(''));
    });
  });
  return out.join('')||'<div class="hint">没有部件</div>';
}

export function renderArmor(){
  const d=A, K=V3OPT.kinds;
  HAS_TURRET_GROUP=(d.groups||[]).some(g=>String(g.group||'').toLowerCase().startsWith('turret'));
  // 问题 8：只有服务端给了 in3d 字段才显示「位置 / 3D」两列（旧服务端 = 整列不显示）
  HAS_PART3D=(d.parts||[]).some(p=>p && ('in3d' in p));
  const gsum={};
  (d.groups||[]).forEach(g=>{gsum[g.group]=g});
  // 逐部件分类 → 部位 → 组 → 部件
  const sec={}, shown=[];
  (d.parts||[]).forEach(p=>{
    if(OPT.hideInternal&&p.internal) return;
    if(OPT.skipNonArmor&&isNoisePart(p.leaf||p.name)) return;
    if(HAS_PART3D&&OPT.miss3d&&p.in3d!==false) return;   // 「只看 3D 看不到的部件」
    shown.push(p);
    const k=kindOfArmorPart(p);
    const s=sec[k]||(sec[k]={});
    (s[p.group]||(s[p.group]=[])).push(p);
  });
  const st3=d.stats||{};
  const n3d=(d.parts||[]).filter(p=>p.in3d===true).length;
  const nno3d=(d.parts||[]).filter(p=>p.in3d===false).length;
  const gorder=(d.groups||[]).map(g=>g.group);
  const kindCount={};
  KIND_ORDER.forEach(k=>{kindCount[k]=Object.values(sec[k]||{}).reduce((a,b)=>a+b.length,0)});
  const chips=KIND_ORDER.map(k=>`<span class="chip ${K[k]?'on':''}" data-kind="${k}"
      title="${esc(KIND_NOTE[k])}">${esc(KIND_SHORT[k])} ${kindCount[k]}</span>`).join('');
  const shownKinds=KIND_ORDER.filter(k=>K[k]&&kindCount[k]);
  const sections=shownKinds.map(k=>{
    const gs=sec[k]||{};
    const order=gorder.filter(g=>gs[g]);
    return `<details class="armor-sec" data-kind="${k}" open>
      <summary><b>${esc(KIND_SHORT[k])}</b>
        <span class="tag">${kindCount[k]} 件 / ${order.length} 组</span>
        <span class="hint">${esc(KIND_NOTE[k])}</span></summary>
      <div class="asec-body">${order.map(g=>armorGroupRow(
          gsum[g]||{group:g,defaults:{},internal:false,withArmor:0}, k, gs[g])).join('')}</div>
    </details>`;
  }).join('')||'<div class="hint">当前筛选下一个部件都没有 —— 上面 chips 放宽一点再看看</div>';

  $('#tabbox').innerHTML=`
  <div class="card">
    <h3>${esc(d.name)} <span class="sub">${esc(d.unit)} · ${esc(d.kind)} · ${esc(d.blk)}</span>
      <span class="tag">部件 ${d.stats.total}</span><span class="tag ok">核心装甲 ${d.stats.coreArmor}</span>
      ${HAS_PART3D?`<span class="tag" title="3D 预览里能看到独立网格的部件数">3D 可见 ${n3d}</span>
      ${nno3d?`<span class="tag bad" title="伤害模型里有记录、但 3D 模型里没有独立几何的部件数（3D 预览里看不到，属游戏数据本身）">无独立模型 ${nno3d}</span>`:''}`:''}
      <span class="tag">正面 ${d.stats.zones.front} / 侧面 ${d.stats.zones.side} / 顶部 ${d.stats.zones.top} / 底部 ${d.stats.zones.bottom}</span>
      ${d.wpcostKey?`<span class="tag">wpcost ${esc(d.wpcostKey)}</span>`:''}</h3>
    ${ALERT_ARMOR}
    <div class="hint" style="margin:var(--sp-2) 0 var(--sp-3);display:flex;gap:var(--sp-4);flex-wrap:wrap;align-items:center"><b style="color:var(--acc)">${esc(I18N.t('ui.text.11206'))}</b><span>部位厚度 armorThickness · 装甲质量 armorQuality · 材质 armorClass · 部件 HP hp</span><button type="button" class="sm ghost" data-glossary-open="armor">${esc(I18N.t('ui.text.11177'))}</button><span>${esc(I18N.t('ui.text.11207'))}：伤害倍率 ke/ce、ERA、复合/间隙装甲、DamageParts 细项与下方批量/ERA 工具</span></div>
    ${HAS_PART3D?`<div class="alert info"><b>「位置 / 3D」两列</b>：位置按部件名与分组推断（如 <code>optic_turret_03_dm</code> → 炮塔 · 观瞄设备）。
      「3D」列由工具解出这台车的模型节点名后逐个比对：命中 → <b>3D 可见</b>；没命中 → <b>无独立模型</b>
      （伤害模型 DamageParts 里有这条记录，但 3D 模型里没有它的几何，本来就不参与 3D 渲染 —— 不是工具漏画）。
      勾「只看 3D 看不到的」可单独筛出这类部件。</div>`:''}
    <div class="toolbar">
      <button class="primary" id="btnBatch">按部位批量设置 ${OPT.field}</button>
      <select id="selField">
        <option value="装甲质量" ${OPT.field==='装甲质量'?'selected':''}>批量写入装甲质量（影响抗穿）</option>
        <option value="标称厚度" ${OPT.field==='标称厚度'?'selected':''}>批量写 标称厚度（只影响显示）</option>
      </select>
      <label><input type="checkbox" id="cbSkip" ${OPT.skipNonArmor?'checked':''}> 排除非装甲件</label>
      <label><input type="checkbox" id="cbInt" ${OPT.hideInternal?'checked':''}> 隐藏内部件</label>
      ${HAS_PART3D?`<label title="只显示「伤害模型里有、但 3D 模型里没有独立网格」的部件（问题 8：3D 里看不到的那些）"><input type="checkbox" id="cbMiss3d" ${OPT.miss3d?'checked':''}> 只看 3D 看不到的</label>`:''}
      <label><input type="checkbox" id="cbGd" ${OPT.groupDefaults?'checked':''}> 同时应用到该部位全部部件</label>
      <span class="sp"></span>
      <span class="hint">当前显示 ${shown.length} / 全部 ${d.stats.total} 件</span>
    </div>
    <div class="hint">排除的前缀：track_* · wheel_* · gun_barrel* · decor_*　｜
      <b>ex_armor_* 不排除</b>：它们属于「附加装甲」，在下面单独成组，可直接改。
      内部件分组：ammo · crew · fuel_tanks · equipment_body_turret …</div>
    <div class="kindbar">${chips}<span class="hint">← 和「3D 装甲视图」的部位筛选是同一份状态</span></div>
    <div class="toolbar" style="margin-top:var(--sp-4)">
      <span class="hint">批量 ERA（爆反）厚度/显示值：</span>
      <label title="${esc(I18N.t('ui.text.10690'))}">${esc(I18N.t('ui.text.10790'))} <input id="era_th" style="width:60px" placeholder="留空不改"></label>
      <label title="${esc(I18N.t('ui.text.10692'))}">${esc(I18N.t('ui.text.10693'))} <input id="era_hp" style="width:60px" placeholder="留空不改"></label>
      <label title="${esc(I18N.t('ui.text.10694'))}">${esc(I18N.t('ui.text.10695'))} <input id="era_sc" style="width:56px" placeholder="留空不改"></label>
      <label title="${esc(I18N.t('ui.text.10696'))}">${esc(I18N.t('ui.text.10697'))} <select id="era_sh" style="width:78px"><option value="">—</option><option value="1">${esc(I18N.t('ui.text.10698'))}</option><option value="0">${esc(I18N.t('ui.text.10699'))}</option></select></label>
      <button class="primary" id="btnEraBatch">应用到勾选的 ERA 组</button>
      <button class="ghost" id="btnEraAll">全选 ERA 组</button>
      <button class="ghost" id="btnEraNone">清空</button>
      <span class="sp"></span>
      <span class="hint" id="era_sel_cnt">已选 ${BATCH_ERA.size} 个 ERA 组</span>
    
        <div class="hint" style="margin-top:var(--sp-3)">${esc(I18N.t('ui.text.10791'))}</div></div>
  </div>
  <div class="card" id="compMatCard"><h3>${esc(I18N.t('ui.text.10702'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10703'))}</div>
    <div id="compMatList"><div class="hint">${esc(I18N.t('ui.text.10704'))}</div></div>
  </div>
  <div class="card"><h3>按部位分组 <span class="sub">每个组一个可折叠小节；组标题行就是该组默认值，可直接改</span>
      <span class="tag">${shownKinds.length} 个部位</span>
      <span class="tag">${shown.length} 件</span></h3>
    ${sections}
  </div>
  <div class="card"><h3>部件树 <span class="sub">点部件跳到上面的表格</span></h3>
    <details><summary>展开 / 收起（和上面同一套分部位目录）</summary>
      <div id="tree">${treeHtml(sec,gorder,kindCount)}</div></details>
  </div>`;

  // 复合材质成分比例（坦克/舰船 armor_classes.blk + 飞机 armorclasses.blk 的复合类）
  (async()=>{
    const box=$('#compMatList'); if(!box) return;
    try{
      const j=await api('/api/materials-detail');
      const items=(j&&j.items)||[];
      if(!items.length){ box.innerHTML='<div class="hint">'+esc(I18N.t('ui.text.10705'))+'</div>'; return; }
      box.innerHTML=items.map(c=>{
        const cells=Object.entries(c.mix||{}).map(([k,v])=>
          `<span class="matf"><label>${esc(k)}</label><input data-mix="${esc(c.name)}|${esc(k)}" value="${num(v)}" data-orig="${num(v)}" title="${esc(I18N.t('ui.text.10680',{t1:k}))}"></span>`).join('');
        return `<div class="agrp"><div class="agrp-head"><span class="tag bad">全局生效</span><span class="tag">${esc(c.name)}</span>${cells}</div></div>`;
      }).join('');
      bindAirInputs();
    }catch(e){ box.innerHTML='<div class="alert">'+esc(I18N.t('ui.text.10704'))+'</div>'; }
  })();
  $('#selField').onchange=async e=>{OPT.field=e.target.value;if((await flushPendingEdits())===false) return;renderArmor()};
  $('#cbSkip').onchange=async e=>{OPT.skipNonArmor=e.target.checked;if((await flushPendingEdits())===false) return;renderArmor()};
  $('#cbInt').onchange=async e=>{OPT.hideInternal=e.target.checked;if((await flushPendingEdits())===false) return;renderArmor()};
  const _cbMiss=$('#cbMiss3d'); if(_cbMiss) _cbMiss.onchange=async e=>{OPT.miss3d=e.target.checked;if((await flushPendingEdits())===false) return;renderArmor()};
  $('#cbGd').onchange=e=>{OPT.groupDefaults=e.target.checked};
  $('#btnBatch').onclick=batchDialog;
  // 批量 ERA 勾选 + 应用
  const eraSelCnt=()=>{const c=$('#era_sel_cnt');if(c)c.textContent='已选 '+BATCH_ERA.size+' 个 ERA 组'};
  $$('#tabbox input[data-era-g]').forEach(cb=>{
    cb.onchange=()=>{
      if(cb.checked) BATCH_ERA.add(cb.dataset.eraG); else BATCH_ERA.delete(cb.dataset.eraG);
      eraSelCnt();
    };
  });
  const allEraGroups=()=>$$('#tabbox input[data-era-g]').map(cb=>cb.dataset.eraG);
  const ba=$('#btnEraAll'); if(ba) ba.onclick=()=>{allEraGroups().forEach(g=>BATCH_ERA.add(g));$$('#tabbox input[data-era-g]').forEach(cb=>cb.checked=true);eraSelCnt()};
  const bn=$('#btnEraNone'); if(bn) bn.onclick=()=>{BATCH_ERA.clear();$$('#tabbox input[data-era-g]').forEach(cb=>cb.checked=false);eraSelCnt()};
  const bb=$('#btnEraBatch'); if(bb) bb.onclick=async()=>{
    if(!BATCH_ERA.size){toast('先勾选要调整的 ERA 组');return}
    // KE/CE（显示值）已移除：实际防护只由「厚度」决定
    const th=$('#era_th').value.trim(), hp=$('#era_hp').value.trim(), sc=$('#era_sc').value.trim();
    const shSel=$('#era_sh'); const sh=shSel?shSel.value:'';
    if(!th&&!hp&&!sc&&sh===''){toast(I18N.t('ui.text.10700'));return}
    for(const [v,nm] of [[th,I18N.t('ui.text.10691')],[hp,I18N.t('ui.text.10693')],[sc,I18N.t('ui.text.10695')]]){
      if(v!=='' && (isNaN(Number(v)) || Number(v)<0)){ toast(nm+' '+I18N.t('ui.text.10701')); return; }
    }
    const _ech={kind:'era_batch',unit:curUnit,groups:[...BATCH_ERA],
                thickness:th||null,hp:hp||null,stopChance:sc||null,
                shatters:(sh===''?null:(sh==='1'))};
    const r=await post('/api/save',{changes:[_ech]});
    if(r.ok){toast('已批量写入 '+r.results[0].wrote.length+' 处（内存）');appliedChanges++;await flushPendingEdits();await refetchData();renderArmor()}
    else toast('失败：'+esc(r.results?.[0]?.error||r.error));
  };
  // 部位 chips：改的就是 3D 视图用的那份 V3OPT.kinds，改完立刻推给 3D
  // 先 flush 未写入的表格改动，否则 renderArmor() 会用旧 A 重填 input、把改动冲掉
  $$('.kindbar .chip').forEach(e=>e.onclick=async ()=>{
    const k=e.dataset.kind;
    V3OPT.kinds[k]=!V3OPT.kinds[k];
    pushKinds();
    await flushPendingEdits();
    renderArmor();
  });
  $$('#tree .ti').forEach(e=>e.onclick=()=>{
    const [g,n]=e.dataset.jump.split('|');
    const tr=document.querySelector(`tr[data-row="${cssq(g+'|'+n)}"]`);
    $$('#tree .ti').forEach(x=>x.classList.remove('on')); e.classList.add('on');
    if(tr){tr.classList.add('hl');tr.scrollIntoView({block:'center'});
      setTimeout(()=>tr.classList.remove('hl'),1600)}
    else toast('该部件被过滤隐藏了（勾掉“排除非装甲件/隐藏内部件”再看）');
  });
  $$('#tabbox input,#tabbox select').forEach(inp=>{
    inp.addEventListener('input',()=>{
      inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
      // 实时预览（④）：改了 thickness/quality → 重算该行的「有效抗穿」
      const f=inp.dataset.f;
      if((f==='thickness'||f==='quality')&&inp.dataset.g&&inp.dataset.n){
        const g=inp.dataset.g, n=inp.dataset.n;
        const cell=document.querySelector(`td[data-eff="${cssq(g+'|'+n)}"]`);
        if(cell){
          const t=document.querySelector(`input[data-g="${cssq(g)}"][data-n="${cssq(n)}"][data-f="thickness"]`);
          const q=document.querySelector(`input[data-g="${cssq(g)}"][data-n="${cssq(n)}"][data-f="quality"]`);
          const tv=t?parseFloat(t.value):NaN, qv=q?parseFloat(q.value):NaN;
          cell.textContent=(!isNaN(tv)&&!isNaN(qv))?((Math.round(tv*qv*10)/10)+' mm'):'—';
        }
      }
  // 表格 ↔ 3D 联动：点哪一行就记住哪个部件，切到「3D 装甲视图」会直接高亮它
    });
  });
  $$('#tabbox tbody tr[data-part]').forEach(tr=>{
    if(WANTPART&&tr.dataset.part===WANTPART) tr.classList.add('hl');
    tr.addEventListener('click',()=>{WANTPART=tr.dataset.part});
  });
}

export /* ---- 批量对话框 */
function batchDialog(){
  const zones={front:'正面组',side:'侧面组',top:'顶部组',bottom:'底部组'};
  const isQ=OPT.field==='装甲质量';
  $('#dlg').innerHTML=`<h3>按部位批量设置 ${isQ?'装甲质量':'标称厚度'}</h3>
    <div class="alert info">按名字自动识别：front/mask/shield/trunnion → 正面；side/back → 侧面；top → 顶部；bottom → 底部。
    留空 = 该组不动。${OPT.skipNonArmor?'<b>当前：排除非装甲件</b>':''}${OPT.groupDefaults?'　<b>同时应用到该部位全部部件</b>':''}</div>
    <div class="kv">${Object.entries(zones).map(([z,n])=>
      `<div><label>${n}（${z}）</label><input id="bz_${z}" placeholder="留空不改" value="${isQ?'20':'150'}"></div>`).join('')}</div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="bgo">写入表格</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#bgo').onclick=()=>{
    const zones={};
    for(const z of ['front','side','top','bottom']){
      const v=$('#bz_'+z).value.trim(); if(v!=='') zones[z]=v;
    }
    if(!Object.keys(zones).length){toast('四个值都空着');return}
    const field=OPT.field==='装甲质量'?'quality':'thickness';
    let n=0;
    A.parts.forEach(p=>{
      if(OPT.hideInternal&&p.internal)return;
      if(OPT.skipNonArmor&&isNoisePart(p.leaf||p.name))return;
      if(zones[p.zone]===undefined)return;
      const inp=document.querySelector(`input[data-g="${cssq(p.group)}"][data-n="${cssq(p.name)}"][data-f="${field}"]`);
      if(!inp)return;
      inp.value=zones[p.zone]; inp.classList.add('changed'); n++;
    });
    closeDlg(); toast(`已填入 ${n} 个部件（点「保存并安装到游戏」落盘）`);
  };
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.cnPart = cnPart;

document.addEventListener('click', (e)=>{
  const b = e.target && e.target.closest ? e.target.closest('[data-armor-more]') : null;
  if(!b) return;
  const gk=b.dataset.armorMore; ARMOR_LIMIT[gk]=(ARMOR_LIMIT[gk]||80)+200;
  if(typeof renderArmor==='function') renderArmor();
});

window.armorPartRow = armorPartRow;
window.isNoisePart = isNoisePart;
window.pushKinds = pushKinds;
window.partWeight = partWeight;
window.armorGroupRow = armorGroupRow;
window.treeHtml = treeHtml;
window.renderArmor = renderArmor;
window.batchDialog = batchDialog;
