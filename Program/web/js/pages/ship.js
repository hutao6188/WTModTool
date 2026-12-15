export /* ============================================================================
 * WT 改模工具 · 舰船页（B4 逐页迁移，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用页面渲染函数，
 *   所以页面函数必须保持经典脚本语义：顶层 function 声明天然进 window，
 *   全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03（在已有 pages/* 之后）：
 *   <script src="/js/pages/ship.js?v=3.9.6.3.dev"></script>
 * 维护：本文件只做逐字符搬运，**不要在这里顺手重构**；改逻辑请另开提交。
 *      迁回/回滚：python B4-migrate.py restore ship（team/work/wtmodtool/refactor2）。
 * ========================================================================== */

/* 以下函数自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ==================================================================== 舰船页 */
/* 舰船 DamageParts 与坦克同构（组 → 部件），但字段不同（实测 bismarck/yamato 各 40 组）：
   - 只有 armorThickness（真实毫米，舰船装甲真正生效的就是它）+ armorClass
     （ship_RHA 轧制 / ship_RGA / ship_structural_steel / tank_barrel / ships_oil_fuel_tank …）
   - 没有 armorQuality / armorEffectiveThicknessMax（实测 0 处）→ 所以只改厚度 + 材质。 */
function shipCn(n){
  const s=String(n||'').toLowerCase();
  const rules=[
    [/^armor_belt/, '主装甲带'], [/^armor_cit/, '核心区装甲'],
    [/^turret_0*1_front/, '炮塔正面 I'], [/^turret_0*2_front/, '炮塔正面 II'],
    [/^turret_0*3_front/, '炮塔正面 III'], [/^turret_0*4_front/, '炮塔正面 IV'],
    [/^turret_0*1_side/, '炮塔侧面 I'], [/^turret_0*2_side/, '炮塔侧面 II'],
    [/^turret_0*3_side/, '炮塔侧面 III'], [/^turret_0*4_side/, '炮塔侧面 IV'],
    [/^turret_0*1_back/, '炮塔后面 I'], [/^turret_0*2_back/, '炮塔后面 II'],
    [/^turret_0*1_top/, '炮塔顶部 I'], [/^turret_0*2_top/, '炮塔顶部 II'],
    [/^turret_0*1_bottom/, '炮塔底部 I'], [/^turret_0*2_bottom/, '炮塔底部 II'],
    [/^turret_side/, '炮塔侧面'], [/^turret_back/, '炮塔后面'], [/^turret_top/, '炮塔顶部'],
    [/^turret_bottom/, '炮塔底部'], [/^gun_mask/, '炮盾'],
    [/^superstructure_side/, '上层建筑侧面'], [/^superstructure_front/, '上层建筑正面'],
    [/^superstructure_back/, '上层建筑后面'], [/^superstructure/, '上层建筑'],
    [/^bulkhead/, '横向舱壁'], [/^cover/, '装甲甲板/盖板'], [/^mid_bottom/, '船底'],
    [/^bulge/, '防雷凸出部'], [/^shaft/, '推进轴'], [/^armor/, '装甲'],
  ];
  for(const r of rules){ if(r[0].test(s)) return r[1]; }
  return '';
}

export function shipPartRow(p){
  const cn=shipCn(p.name);
  return `<tr data-row="${esc(p.group)}|${esc(p.name)}" data-part="${esc(p.name)}">
    <td class="pname"><span class="g">${esc(p.group)}/</span>${esc(p.name)}
      ${cn?`<span class="cn">（${cn}）</span>`:''}
      ${p.internal?'<span class="tag bad">内部结构</span>':''}
      ${p.nonArmor?'<span class="tag bad">非装甲</span>':''}</td>
    <td><input data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="thickness"
        value="${num(p.thickness)}" data-orig="${num(p.thickness)}"></td>
    <td><input data-g="${esc(p.group)}" data-n="${esc(p.name)}" data-f="hp"
        value="${num(p.hp)}" data-orig="${num(p.hp)}" title="${esc(ARMOR_TIPS.hp)}"></td>
    <td class="hint">${esc(num(p.class))}</td>
    <td class="hint">${esc(p.zoneLabel)}</td></tr>`;
}

export function shipGroupRow(g, parts){
  const gd=g.defaults||{};
  const gsum=[`厚度 ${gd.armorThickness!=null?num(gd.armorThickness)+' mm':'—'}`,
              `生命值 ${gd.hp!=null?num(gd.hp):'—'}`,
              `材质 ${gd.armorClass!=null?gd.armorClass:'—'}`].join(' · ');
  const bad=[];
  if(g.internal) bad.push('<span class="tag bad">内部结构</span>');
  if(g.withArmor) bad.push(`<span class="tag ok">${g.withArmor} 件自带值</span>`);
  const gg=(f,v,ph,wide)=>`<input ${wide?'class="wide"':''} data-gg="${esc(g.group)}" data-f="${f}" value="${v==null?'':esc(num(v))}" data-orig="${v==null?'':esc(num(v))}" placeholder="${esc(ph)}">`;
  return `<div class="agrp" data-group="${esc(g.group)}">
    <div class="agrp-head"><b class="mono" title="${esc(g.group)}">${esc(g.groupCn||g.group)}</b>
      <span class="tag">${parts.length} 件</span>${bad.join('')}
      <span class="sp"></span>
      <span class="hint">组默认值（子件没写自己的值就继承它）</span></div>
    <div class="agrp-def">
      <label>装甲厚度 ${gg('thickness',gd.armorThickness,'继承')}</label>
      <label title="${esc(ARMOR_TIPS.hp)}">生命值 hp ${gg('hp',gd.hp,'继承')}</label>
      <label>装甲材质 ${gg('class',gd.armorClass,'如 ship_RHA',true)}</label>
      <span class="hint">组节点现在：${esc(gsum)}</span></div>
    <div class="agrp-body"><table>
      <thead><tr><th>部件名</th><th>装甲厚度</th><th>生命值 hp</th><th>装甲材质</th><th>所属部位</th></tr></thead>
      <tbody>${sortParts(parts).map(shipPartRow).join('')}</tbody></table></div>
  </div>`;
}

export function shipShellRowHtml(g,s){
  const reg=s.registered;
  const ammo=reg?`<input data-am="ammoCount" data-mod="${esc(s.id)}" data-belt="${esc(s.id)}" data-link="supply|${esc(s.id)}|ammoCount" value="${num(s.mod.ammoCount)}"
      data-orig="${num(s.mod.ammoCount)}" placeholder="wpcost ammoCount" title="备弹 ammoCount">
    <input data-am="maxCount" data-mod="${esc(s.id)}" data-belt="${esc(s.id)}" value="${num(s.mod.maxCount)}"
      data-orig="${num(s.mod.maxCount)}" placeholder="wpcost maxCount" title="备弹 maxCount">
    <button type="button" class="sm" data-revert-ammo="1" data-mod="${esc(s.id)}" title="把该弹种的备弹 ammoCount/maxCount 还原为原版（client 归档原值），只动这两个数，不动别的弹种">还原备弹</button>`
    :'<span class="hint">wpcost 无此弹种（无备弹条目）</span>';
  const rows=s.bullets.map(bl=>{
    const kin=bl.kinetic||{};
    return `<tr>
      <td class="pname" title="${esc(bl.bulletName||'')}">${esc(wname(bl.bulletName,bl.bulletType))}<span class="tag">${esc(bl.bulletType||'')}</span></td>
      <td><input data-bf="mass" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(bl.mass)}" data-orig="${num(bl.mass)}"></td>
      <td><input data-bf="explosiveMass" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(bl.explosiveMass)}" data-orig="${num(bl.explosiveMass)}"></td>
      <td><input data-bf="speed" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(bl.speed)}" data-orig="${num(bl.speed)}"></td>
      <td><input data-kf="demarrePenetrationK" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(kin.demarrePenetrationK)}" data-orig="${num(kin.demarrePenetrationK)}"></td>
      <td><input data-bf="bulletCount" data-int="1" data-blk="${esc(g.path)}" data-belt="${esc(s.id)}" data-ci="${bl.i}"
        value="${num(bl.bulletCount)}" data-orig="${num(bl.bulletCount)}"></td>
    </tr>`;
  }).join('');
  return `<div class="belt">
    <div class="bh"><span class="id">${esc(s.id)}</span>
      <span class="tag">${s.kind==='default'?'默认弹':'弹种'}</span>
      ${reg?'<span class="tag ok">已注册 wpcost</span>':'<span class="tag">未注册</span>'}
      <span class="sp"></span><span class="hint">备弹</span>${ammo}</div>
    <div class="bb"><div style="max-height:420px;overflow:auto"><table>
      <thead><tr><th>弹名 bulletName</th><th>弹重 mass</th><th>装药 explosiveMass</th><th>初速 speed</th><th>穿深系数 K</th><th>bulletCount</th></tr></thead>
      <tbody>${rows}</tbody></table></div></div></div>`;
}

export function shipWeaponsHtml(d){
  const sw=d.shipWeapons;
  if(!sw||!sw.weapons||!sw.weapons.length) return '<div class="hint">该舰没有 commonWeapons（旧格式，见下）。</div>';
  const byGroup={};
  sw.weapons.forEach(g=>{(byGroup[g.groupCn]=byGroup[g.groupCn]||[]).push(g)});
  const order=['主炮','副炮','防空','鱼雷','水雷','火箭','火箭(副)','火箭(三)','深弹','迫击炮','烟幕','特殊'];
  const keys=[...new Set([...order.filter(k=>byGroup[k]),...Object.keys(byGroup)])];
  return keys.map(gn=>{
    const gs=byGroup[gn];
    const guns=gs.map(g=>`<div class="belt">
      <div class="bh"><span class="id mono">${esc(g.blk)}</span>
        <span class="tag">挂点×${g.mounts}</span>
        ${g.categoryCn?`<span class="tag">${esc(g.categoryCn)}</span>`:''}
        ${g.bullets!=null?`<span class="tag">weapon.bullets ${g.bullets}</span>`:''}
        ${g.torpedo&&g.torpedo.explosiveMass!=null?`<span class="tag mis" title="鱼雷当量 explosiveMass">当量 ${num(g.torpedo.explosiveMass)}</span>`:''}
        ${g.bomb&&g.bomb.explosiveMass!=null?`<span class="tag mis" title="装药 explosiveMass">当量 ${num(g.bomb.explosiveMass)}</span>`:''}
        ${(g.presets||[]).length>1?`<span class="tag" title="${esc(g.presets.join(' / '))}">出现于 ${g.presets.length} 个预设</span>`:''}
        ${g.stats.shotFreq?`<span class="tag">${shotFreqShort(g.stats.shotFreq)}</span>`:''}
        ${g.stats.dropSpeed!=null?`<span class="tag" title="投放初速 dropSpeed（weaponPresets 里逐具写的数值）">投深 ${g.stats.dropSpeedMin!=null&&g.stats.dropSpeedMin!==g.stats.dropSpeed?`${num(g.stats.dropSpeedMin)}~`:''}${num(g.stats.dropSpeed)} m/s</span>`:''}
        ${g.error?`<span class="tag bad">${esc(g.error)}</span>`:''}</div>
      <div class="bb">${g.shells.map(s=>shipShellRowHtml(g,s)).join('')||`<div class="hint">${g.category==='torpedo'?'鱼雷没有弹链，当量/口径见上方标签':'无可编辑弹种'}</div>`}</div></div>`).join('');
    return `<div class="agrp"><div class="agrp-head"><b>${esc(gn)}</b><span class="tag">${gs.reduce((a,g)=>a+g.mounts,0)} 门 / ${gs.reduce((a,g)=>a+g.shells.length,0)} 弹种</span></div>${guns}</div>`;
  }).join('');
}

export function oldShipArmorHtml(d){
  const matCards=(d.oldMaterials||[]).map(m=>{
    const mat=m.material;
    let body='';
    if(mat&&mat.kind==='armor'){
      const mi=(k,l)=>mat[k]!==undefined
        ?`<span class="matf"><label>${l}</label><input data-mat="${esc(mat.name)}" data-mf="${k}" value="${num(mat[k])}" data-orig="${num(mat[k])}"></span>`:'';
      body=`<span class="tag">${esc(mat.name)}</span>${mi('armorThickness','物理厚度')}${mi('armorThrough','等效抗穿')}`;
    }else{
      body=`<span class="tag">${esc(m.group)}</span><span class="hint">材质库中无此键</span>`;
    }
    const parts=m.parts.map(p=>`${esc(p.name)}<span class="cn"> hp ${num(p.hp)}</span>`).join('、');
    return `<div class="agrp"><div class="agrp-head"><span class="tag bad">全局生效</span>${body}<span class="sp"></span></div>
      <div class="hint">${m.parts.length} 件：${parts}</div></div>`;
  }).join('');
  return `<div class="card"><h3>旧格式舰船 · 装甲（材质类） <span class="sub">${esc(d.unit)}</span></h3>
    <div class="alert"><b>这台是旧格式舰船</b>：装甲在 <code>DamageParts</code> 的<b>材质类分组</b>
      （<code>steel</code>/<code>armor40</code>，同飞机结构），厚度/等效在<b>全局材质库</b>
      <code>armorclasses.blk</code>（改一处全局生效）。没有 <code>wpcost</code> 条目，故无备弹可改。</div>
    <div class="agrp-head"><b>装甲材质（可改，全局生效）</b></div>${matCards||'<div class="hint">无</div>'}
  </div>`;
}

export function oldShipWeaponsHtml(d){
  const wrows=(d.oldWeapons||[]).map((w,i)=>
    `<tr><td>${i}</td><td class="pname">${esc(w.blk)}</td><td>${num(w.speedYaw)}</td><td>${num(w.speedPitch)}</td></tr>`).join('');
  return `<div class="card"><h3>旧格式舰船 · 武器（只读） <span class="sub">${esc(d.unit)}</span></h3>
    <div class="alert info"><b>旧格式</b>：武器在顶层 <code>weapon×N</code>（非 <code>commonWeapons/Weapon</code>），无 <code>triggerGroup</code>，
      炮文件指向 <code>groundModels_weapons/*.blk</code>（扁平文件，顶层 <code>bullet</code> 弹链）。
      弹种参数请在「弹药」页签编辑（已支持顶层 weapon）。</div>
    <table><thead><tr><th>#</th><th>blk</th><th>speedYaw</th><th>speedPitch</th></tr></thead><tbody>${wrows}</tbody></table>
  </div>`;
}

export function shipGuard(){
  const d=A;
  if(d.kind!=='ship'){
    $('#tabbox').innerHTML=`<div class="alert">当前载具是 <b>${esc(d.kind)}</b>（${esc(d.unit)}），
      舰船页签只在选「海军」载具时可用。左侧把类型切到<b>海军</b>再选一艘。</div>`;
    return null;
  }
  return d;
}

export function bindShipInputs(){
  $$('#tabbox input').forEach(inp=>inp.addEventListener('input',()=>{
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  }));
}

export function renderShipArmor(){
  const d=shipGuard(); if(!d) return;
  if(d.oldFormat){ $('#tabbox').innerHTML=oldShipArmorHtml(d); bindShipInputs(); return; }
  const gmap={}; (d.groups||[]).forEach(g=>{gmap[g.group]=g});
  const order=(d.groups||[]).map(g=>g.group);
  const visible=(d.parts||[]).filter(p=>!(OPT.hideInternal&&p.internal));
  const gsec={};
  visible.forEach(p=>{(gsec[p.group]||(gsec[p.group]=[])).push(p)});
  const nInternal=(d.parts||[]).filter(p=>p.internal).length;
  const nArmor=visible.length;
  const sections=order.filter(g=>gsec[g]).map(g=>
    shipGroupRow(gmap[g]||{group:g,defaults:{},internal:false,withArmor:0},gsec[g])).join('');

  $('#tabbox').innerHTML=`
  <div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)} · ${esc(d.kind)} · ${esc(d.blk)}</span>
    <span class="tag">部件 ${d.stats.total}</span><span class="tag ok">装甲 ${d.stats.coreArmor}</span>
    <span class="tag">${nInternal} 件内部结构</span>
    ${d.wpcostKey?`<span class="tag">wpcost ${esc(d.wpcostKey)}</span>`:''}</h3>
    <div class="alert info"><b>舰船装甲 = <code>armorThickness</code>（真实毫米，舰船真正生效的抗穿就是它）+ <code>armorClass</code></b>
      （ship_RHA 轧制 / ship_RGA / ship_structural_steel 结构钢）。
      实测 bismarck / yamato 的 DamageParts 里<b>没有 armorQuality / armorEffectiveThicknessMax</b>，
      所以这里只改厚度与材质。主装甲带 <code>belt_armor_plates</code>、核心区 <code>citadel_armor*</code>、
      炮塔 <code>turret_armor</code>、炮盾 <code>gun_masks</code> 是真正要改的装甲；舱室/炮座/设备是内部结构（默认隐藏）。</div>
    <div class="toolbar">
      <label><input type="checkbox" id="cbShipInt" ${OPT.hideInternal?'checked':''}> 隐藏内部结构（舱室/炮座/设备）</label>
      <span class="sp"></span>
      <span class="hint">当前显示 ${nArmor} / 全部 ${d.stats.total} 件</span>
    </div>
  </div>
  <div class="card"><h3>舰船装甲 · 分组 <span class="sub">组标题行 = 组默认值；子件写了自己的值就显示自己那份</span></h3>
    ${sections||'<div class="hint">当前筛选下没有装甲件（把「隐藏内部结构」勾掉再看看）</div>'}
  </div>`;

  $('#cbShipInt').onchange=async e=>{OPT.hideInternal=e.target.checked;if((await flushPendingEdits())===false) return;renderShipArmor()};
  bindShipInputs();
}

export function renderShipWeapons(){
  const d=shipGuard(); if(!d) return;
  if(d.oldFormat){ $('#tabbox').innerHTML=oldShipWeaponsHtml(d); bindShipInputs(); return; }
  $('#tabbox').innerHTML=`
  <div class="card"><h3>舰船武器 · 弹种与弹量 <span class="sub">${esc(d.name)} · ${esc(d.unit)}</span></h3>
    <div class="alert info"><b>弹种参数（装药/mass/初速/穿深系数 K）在炮文件 <code>navalModels_weapons/*.blk</code></b>；
      <b>备弹在 <code>wpcost → units/${esc(d.unit)}/modifications/&lt;弹种id&gt;/ammoCount + maxCount</code></b>。
      主炮/副炮每节=1 发弹（bulletCount=1 节 25~40 发），防空炮每节=一条弹链（含多弹）。
      <code>demarrePenetrationK</code> 是德马尔穿深公式系数（真正决定穿深）。</div>
    ${shipWeaponsHtml(d)}
  </div>`;
  bindShipInputs();
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.shipCn = shipCn;
window.shipPartRow = shipPartRow;
window.shipGroupRow = shipGroupRow;
window.shipShellRowHtml = shipShellRowHtml;
window.shipWeaponsHtml = shipWeaponsHtml;
window.oldShipArmorHtml = oldShipArmorHtml;
window.oldShipWeaponsHtml = oldShipWeaponsHtml;
window.shipGuard = shipGuard;
window.bindShipInputs = bindShipInputs;
window.renderShipArmor = renderShipArmor;
window.renderShipWeapons = renderShipWeapons;
