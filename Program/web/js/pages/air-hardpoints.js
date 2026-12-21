import { reloadAirPayload } from '/js/pages/air.js';
import { newHardpointAmmoDialog, presetAddAmmoDialog, replaceAmmoDialog, rackSetAmmoDialog, nestRackDialog, modAmmoDialog, newRackDialog } from '/js/pages/air-dialogs.js';

export /* ============================================================================
 * WT 改模工具 · 飞机挂点矩阵/投影（从 pages/air.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/air-hardpoints.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore air-hardpoints。
 * ========================================================================== */

/* 以下符号自 /js/pages/air.js 原样搬入（顺序与原文一致，便于 diff）。 */

function _hpDelBtn(it, h){
  const slot = h.kind==='slot' ? h.index : (h.name||'');
  return `<button class="hp-del" data-hp-del="${esc(it.blk||'')}" data-hp-slot="${esc(slot)}" data-hp-kind="${esc(h.kind)}" title="删除这个挂载">×</button>`;
}

export function _hpChip(it){
  const cat=it.category||'other';
  const lenTag=it.length!=null?` <span class="hint">L${num(it.length)}m</span>`:'';
  const disp = it.cnName || wname(it.name, it.categoryCn);
  const ico = it.icon ? `<img class="hp-ico" src="/api/icon/${encodeURIComponent(it.icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">` : '';
  return `<span class="hp-chip ${esc(cat)}" title="${esc(it.blk||'')}${it.categoryCn?(' · '+esc(it.categoryCn)):''}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}">${ico}${esc(disp)}${it.bullets!=null?(' ×'+num(it.bullets)):''}${lenTag}</span>`;
}

export function rackDragEditorHtml(it){
  const ownVal=(it.ownDragCx!=null)?num(it.ownDragCx):'';
  const ref=it.ref;
  const refVal=(ref&&ref.dragCx!=null)?num(ref.dragCx):'';
  const own=`<div class="mag" style="margin:var(--sp-2) 0"><span class="hint">挂架阻力 dragCx（container 顶层，空 = 未单独设置，实际阻力由引用弹药决定）</span>
    <input data-rack-cx="${esc(it.path||it.blk||'')}" value="${ownVal}" data-orig="${ownVal}" placeholder="${refVal?('同引用弹药 '+refVal):'无'}">
  </div>`;
  const refHtml=ref&&ref.blk?`<div class="mag" style="margin:var(--sp-2) 0"><span class="hint">引用武器阻力 dragCx（<span class="mono">${esc(ref.blk)}</span>）</span>
    <input data-ref-cx="${esc(ref.blk)}" value="${refVal}" data-orig="${refVal}" placeholder="无">
  </div>`:'';
  return own+refHtml;
}

export function hpTierMeta(hs){
  const slots=(hs||[]).filter(h=>h.kind==='slot');
  const tiers=slots.map(s=>s.tier).filter(t=>t!=null&&t!==undefined&&!isNaN(+t));
  if(!tiers.length) return {byCol:{},byIndex:{},slots:[],midline:0};
  const min=Math.min(...tiers), max=Math.max(...tiers), midline=(min+max)/2;
  const byCol={}, byIndex={};
  for(const s of slots){
    if(s.index!=null) byIndex[s.index]=s;
    if(s.tier==null) continue;
    const col=7-Math.round(s.tier-midline);   // 偏移 +7→col0 … -7→col14
    if(col>=0&&col<15&&!byCol[col]) byCol[col]=s;
  }
  return {byCol,byIndex,slots,midline,min,max};
}

export function hpBuildInfo(hs){
  const m={};
  const add=it=>{ if(it&&it.blk&&!m[it.blk]) m[it.blk]=it; };
  for(const h of (hs||[])){
    if(h.kind!=='slot') continue;
    (h.items||[]).forEach(add);
    (h.presets||[]).forEach(p=>(p.items||[]).forEach(add));
  }
  return m;
}

export function hpItemName(it, blk){
  return (it&&(it.cnName||it.name))||wname(blk,blk)||(blk?blk.split('/').pop().replace(/\.blk$/,''):'');
}

export function hpItemIcon(it, blk){
  return (it&&it.icon)||(blk?blk.split('/').pop().replace(/\.blk$/,''):'');
}

export // 悬停卡：按类别（导弹/火箭 / 炸弹 / 吊舱）显示字段
function hpItemCardHtml(it, blk, n){
  if(!it) return '';
  const name=hpItemName(it,blk);
  const cat=it.categoryCn||'';
  const r=it.rocket, b=it.bomb;
  const row=(k,v)=>(v!=null&&v!=='')?`<div class="hp-card-row"><span>${k}</span><b>${v}</b></div>`:'';
  const kg=v=>v!=null?num(v)+' kg':'';
  const mm=v=>v!=null?num(Math.round(v*1000))+' mm':'';
  const mtr=v=>v!=null?num(v)+' m':'';
  const km=v=>v!=null?(v>=1000?num(Math.round(v/100)/10)+' km':num(Math.round(v))+' m'):'';
  const mach=v=>v!=null?num(Math.round(v*100)/100)+' 马赫':'';
  const rows=[];
  if(n>1) rows.push(row('数量','×'+n));
  if(r){
    if(r.mass!=null) rows.push(row('质量',kg(r.mass)+(r.massEnd!=null?'（燃尽 '+num(r.massEnd)+' kg）':'')));
    if(r.length!=null||r.caliber!=null) rows.push(row('长度/口径',(r.length!=null?mtr(r.length):'—')+' / '+(r.caliber!=null?mm(r.caliber):'—')));
    const sp=r.maxSpeed!=null?r.maxSpeed:r.machMax;
    if(sp!=null) rows.push(row('最大速度',mach(sp)));
    const rg=r.rangeMax!=null?r.rangeMax:r.maxDistance;
    if(rg!=null) rows.push(row('射程',km(rg)));
    if(r.loadFactorMax!=null) rows.push(row('最大过载',num(r.loadFactorMax)+' G'));
    if(r.explosiveMass!=null||r.warheadMass!=null) rows.push(row('装药',(r.explosiveMass!=null?kg(r.explosiveMass):'—')+(r.warheadMass!=null?'（战斗部 '+kg(r.warheadMass)+'）':'')));
    if(r.force!=null||r.timeFire!=null) rows.push(row('发动机',(r.force!=null?num(Math.round(r.force))+' N':'—')+' / '+(r.timeFire!=null?num(r.timeFire)+' s':'—')));
  }else if(b){
    if(b.mass!=null) rows.push(row('质量',kg(b.mass)));
    if(b.length!=null||b.caliber!=null) rows.push(row('长度/口径',(b.length!=null?mtr(b.length):'—')+' / '+(b.caliber!=null?mm(b.caliber):'—')));
    if(b.explosiveMass!=null) rows.push(row('装药',kg(b.explosiveMass)));
    if(b.warheadMass!=null) rows.push(row('战斗部',kg(b.warheadMass)));
  }
  if(it.container){
    if(it.ownDragCx!=null) rows.push(row('挂架 dragCx',num(it.ownDragCx)));
    if(it.ref&&it.ref.blk) rows.push(row('引用弹药',wname(it.ref.blk,it.ref.blk)));
  }
  return `<div class="hp-card-cat">${esc(cat)}</div>
    <div class="hp-card-title">${esc(name)}</div>
    ${rows.join('')}
    <div class="hp-card-blk">${esc(blk)}</div>`;
}

export // 展开视图：某个预设编组在所有挂点上的明细（按 slot.order 排，空挂点也列出来）
function hpAmmoCount(meta, slotIndex, presetName, blk){
  /* fix351：「＋1 / －1」改成按挂架备弹 ±1（Weapon.bullets / 容器 bullets），不新增挂架。
     格子里的数字 = 该挂点该 WeaponPreset 里这个 blk 的每挂架发射数
     （Weapon.bullets；容器取容器 bullets）。数据在同一次 /api/ammo 的 slot.presets[].items
     （item.bullets / item.containerBullets）。找不到返回 null → 退回旧的 blks.length。 */
  try{
    const sl=(meta&&meta.byIndex&&meta.byIndex[slotIndex])||null;
    const pr=((sl&&sl.presets)||[]).find(p=>p&&p.name===presetName);
    if(!pr) return null;
    let total=0, any=false;
    for(const it of (pr.items||[])){
      if(((it&&it.blk)||'')!==blk) continue;
      any=true;
      total += (it.totalBullets!=null? Number(it.totalBullets) : (it.bullets!=null? Number(it.bullets) : (it.containerBullets!=null? Number(it.containerBullets):0)));
    }
    return any? total : null;
  }catch(_e){ return null; }
}
function hpMatrixExpHtml(preset, meta){
  const slots=(meta.slots||[]).slice().sort((a,b)=>{
    const oa=(a.order==null?1e9:a.order), ob=(b.order==null?1e9:b.order);
    if(oa!==ob) return oa-ob;
    return (a.index==null?1e9:a.index)-(b.index==null?1e9:b.index);
  });
  const assn={};
  (preset.assignments||[]).forEach(a=>{ if(a&&a.slot!=null) assn[a.slot]=a; });
  const rows=slots.map(s=>{
    const a=assn[s.index];
    const blk=(a&&a.blks&&a.blks[0])||'';
    const it=blk?HP_INFO[blk]:null;
    const _swc=hpAmmoCount(meta, s.index, a.preset||'', blk);
    const n=(_swc!=null)?_swc:((a&&a.blks&&a.blks.length>1)?a.blks.length:1);
    if(a&&blk){
      const icon=hpItemIcon(it,blk);
      // 挂架（容器）：容器项的 cnName 描述的是「里面装的弹」，挂架本身只有 blk 文件名，
      // 所以展开明细里单独补一个挂架标签，否则只能看到弹名、找不到自己选的挂架
      const rackTag=(it&&it.container)
        ? ` <span class="tag" title="挂架（容器）文件：${esc(blk)}">挂架 ${esc(blk.split('/').pop().replace(/\.blk$/i,''))}</span>`
        : '';
      // 换挂架弹：和「按挂点编辑（高级）」里挂架子行的「替换」是同一个动作
      const rackBtn=(it&&it.container)
        ? `<button class="sm ghost" data-rack-set="${esc(it.path||blk)}" title="改这个挂架引用的弹药（改挂架文件的 blk 字段，同型挂架全局生效）">换挂架弹</button>`
        : '';
      // 加挂架：从挂架库选一个复合挂架 → 复制成 _user → 挂到这个挂点（后端按 slotIndex 挂）
      const addRackBtn=`<button class="sm ghost" data-hp-rack="${s.index}" data-hp-rack-group="${esc(preset.name||'')}" title="从挂架库选一个复合挂架，复制成 _user 挂到这个挂点，并加进当前编组">加挂架</button>`;
      return `<div class="hp-exp-row">
        <span class="hp-exp-slot">挂点 #${s.index}</span>
        <span class="hp-exp-item"><img class="hp-ico" src="/api/icon/${encodeURIComponent(icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">${esc(hpItemName(it,blk))}${n>1?' ×'+n:''}${rackTag}</span>
        <span class="hp-ops">
          ${rackBtn}${addRackBtn}
          <button class="sm" data-hp-repl="${esc(blk)}" data-slot="${esc(preset.name||'')}" data-kind="preset">替换</button>
          <button class="sm danger" data-hp-set-ammo="${esc(preset.name||'')}" data-ammo="${esc(blk)}" data-delta="-1" data-slot="${s.index}" data-preset="${esc(a.preset||'')}">删除</button>
        </span></div>`;
    }
    return `<div class="hp-exp-row">
      <span class="hp-exp-slot">挂点 #${s.index}</span>
      <span class="hp-exp-item hint">（空）</span>
      <span class="hp-ops">
        <button class="sm" data-hp-add-preset="${esc(preset.name||'')}" data-slot="${s.index}">添加</button>
        <button class="sm ghost" data-hp-rack="${s.index}" data-hp-rack-group="${esc(preset.name||'')}" title="从挂架库选一个复合挂架，复制成 _user 挂到这个挂点，并加进当前编组">加挂架</button>
      </span></div>`;
  }).join('');
  return `<div class="hp-exp"><div class="hint">展开视图：该预设编组在所有挂点上的挂载（按挂点顺序）</div>${rows}</div>`;
}

export // 综合图矩阵：15 列（+7..-7），行 = 预设编组
function hpMatrixHtml(m){
  const hs=m.hardpoints||[];
  HP_META=hpTierMeta(hs);
  HP_INFO=hpBuildInfo(hs);
  const meta=HP_META;
  const presets=hs.filter(h=>h.kind==='preset').slice().sort((a,b)=>String(a.name||'').localeCompare(String(b.name||'')));
  if(!meta.slots.length || !presets.length) return '';
  // 表头
  const head=['<th class="hp-mx-corner">预设挂载</th>'];
  for(let c=0;c<15;c++){
    const s=meta.byCol[c];
    head.push(s?`<th class="hp-mx-slot" title="挂点 ${s.index} · tier ${s.tier} · order ${s.order}">#${s.index}</th>`
               :'<th class="hp-mx-gray" title="（空）"></th>');
  }
  const headRow=`<tr>${head.join('')}</tr>`;
  // 数据行
  const body=presets.map(p=>{
    const assn={};
    (p.assignments||[]).forEach(a=>{ if(a&&a.slot!=null) assn[a.slot]=a; });
    const cells=[];
    for(let c=0;c<15;c++){
      const s=meta.byCol[c];
      if(!s){ cells.push('<td class="hp-mx-gray" data-hp-gray title="该位置没有挂点"></td>'); continue; }
      const a=assn[s.index];
      const blk=(a&&a.blks&&a.blks[0])||'';
      const it=blk?HP_INFO[blk]:null;
      const _swc=hpAmmoCount(meta, s.index, a.preset||'', blk);
      const n=(_swc!=null)?_swc:((a&&a.blks&&a.blks.length>1)?a.blks.length:1);
      if(a&&blk){
        const icon=hpItemIcon(it,blk);
        const uniq=Array.from(new Set((a&&a.blks)||[])).filter(Boolean);
        const iconHtml=(uniq.length>1)
          ? `<div class="hp-mx-icons hp-mx-stack">${uniq.slice(0,3).map(b=>`<img src="/api/icon/${encodeURIComponent(hpItemIcon(HP_INFO[b],b))}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">`).join('')}${n>1?`<span class="hp-mx-count">${n}</span>`:''}</div>`
          : `<div class="hp-mx-icons"><img src="/api/icon/${encodeURIComponent(icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">${n>1?`<span class="hp-mx-count">${n}</span>`:''}</div>`;
        cells.push(`<td class="hp-mx-cell hp-mx-hit" data-hp-blk="${esc(blk)}" data-hp-n="${n}" data-hp-preset="${esc(p.name||'')}">
          <div class="hp-mx-body">${iconHtml}
            <div class="hp-mx-ops"><button class="sm ghost" data-hp-add-more="${esc(p.name||'')}" data-ammo="${esc(blk)}" data-slot="${s.index ?? ''}" data-preset="${esc(a.preset||'')}" title="${esc(I18N.t('ui.text.10640',{t1:hpItemName(it,blk),t2:(s.index??'')}))}">＋1</button><button class="sm danger" data-hp-ammo-minus="${esc(p.name||'')}" data-ammo="${esc(blk)}" data-delta="-1" data-slot="${s.index ?? ''}" data-preset="${esc(a.preset||'')}" title="${esc(I18N.t('ui.text.10641',{t1:hpItemName(it,blk),t2:(s.index??'')}))}">－1</button></div>
            <div class="hp-mx-cap" style="font-size:10px;line-height:1.15;max-width:72px;margin:var(--sp-1) auto 0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;opacity:.85" title="${esc(hpItemName(it,blk))}${n>1?(' ×'+n):''}">${esc(hpItemName(it,blk))}${n>1?(' ×'+n):''}</div></div></td>`);
      }else{
        cells.push(`<td class="hp-mx-cell hp-mx-empty" data-hp-add-preset="${esc(p.name||'')}" data-slot="${s.index}" title="挂点 ${s.index}（空，点此添加）">
          <div class="hp-mx-body"><span class="hp-mx-plus">＋</span><span class="hp-mx-emptytxt">（空）</span></div></td>`);
      }
    }
    const exp=hpMatrixExpHtml(p,meta);
    return `<tr class="hp-mx-row"><th class="hp-mx-name" data-hp-expand="${esc(p.name||'')}" title="${esc(p.name||'')}">${esc(p.name||'')}</th>${cells.join('')}</tr>
      <tr class="hp-mx-exp" hidden><td colspan="16">${exp}</td></tr>`;
  }).join('');
  return `<div class="hp-mx-wrap"><table class="hp-mx"><thead>${headRow}</thead><tbody>${body}</tbody></table></div>
    <div id="hp-card" class="hp-card"></div>`;
}

export function hardpointRow(h){
  const items = h.items || [];
  const direct = items.filter(it=>!it.container);
  const racks  = items.filter(it=>it.container);
  const slotKey = h.kind==='slot' ? h.index : (h.name||'');
  const label = h.kind==='slot' ? `#${h.index}` : `预设 ${esc(h.name||'')}`;
  const labelTip = h.kind==='slot'
    ? `挂点 ${h.index} · tier ${h.tier!=null?h.tier:'—'} · 顺序 ${h.order!=null?h.order:'—'}`
    : `预设编组 ${esc(h.name||'')}`;
  // 弹药行：替换 / 修改 / 删除
  const ammoRows = direct.map(it=>`
    <div class="hp-line">
      ${_hpChip(it)}
      <input type="number" min="1" max="100000" step="1" class="sm" data-pb="${esc(it.blk||'')}" data-orig="${it.bullets!=null?esc(String(it.bullets)):''}" value="${it.bullets!=null?esc(String(it.bullets)):''}" title="${(window.I18N?I18N.t('ui.text.10992'):'弹数（每挂架/每门）')}" style="width:66px" aria-label="${(window.I18N?I18N.t('ui.text.10991'):'弹数')}">
      <span class="hp-ops">
        <button class="sm" data-repl="${esc(it.blk||'')}" data-slot="${esc(slotKey)}" data-kind="${esc(h.kind)}">替换</button>
        <button class="sm" data-mod="${esc(it.blk||'')}">修改</button>
        <button class="sm danger" data-hp-del="${esc(it.blk||'')}" data-hp-slot="${esc(slotKey)}" data-hp-kind="${esc(h.kind)}">删除</button>
      </span>
    </div>`).join('');
  // 挂架块：替换 / 删除；子弹药：替换 / 修改 / 删除
  const rackRows = racks.map(it=>{
    const ref = it.ref;
    const sub = (ref && ref.blk)
      ? `<div class="hp-sub">
          <span class="hp-chip missile_aam"><img class="hp-ico" src="/api/icon/${encodeURIComponent(ref.icon||ref.iconType||ref.blk.split('/').pop().replace(/\.blk$/,''))}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">${esc(wname(ref.blk))}</span>
          <span class="hp-ops">
            <button class="sm" data-rack-set="${esc(it.path||it.blk||'')}">替换</button>
            <button class="sm" data-mod="${esc(ref.blk)}">修改</button>
            <button class="sm danger" data-hp-del="${esc(ref.blk)}" data-hp-slot="${esc(slotKey)}" data-hp-kind="${esc(h.kind)}">删除</button>
          </span>
        </div>`
      : `<div class="hp-sub hint">└ （未引用弹药） <button class="sm" data-rack-set="${esc(it.path||it.blk||'')}">设弹药</button></div>`;
    return `<div class="hp-rack-block">
      <div class="hp-line">
        ${_hpChip(it)}
        <span class="hp-ops">
          <button class="sm" data-repl="${esc(it.blk||'')}" data-slot="${esc(slotKey)}" data-kind="${esc(h.kind)}">替换</button>
          <button class="sm danger" data-hp-del="${esc(it.blk||'')}" data-hp-slot="${esc(slotKey)}" data-hp-kind="${esc(h.kind)}">删除</button>
        </span>
      </div>
      ${sub}
      ${rackDragEditorHtml(it)}
    </div>`;
  }).join('');
  const ck=(h.customKeys&&Object.keys(h.customKeys).length)
    ?`<div class="hint" style="margin:var(--sp-1) 0">wpcost 可挂清单：${Object.entries(h.customKeys).filter(([k])=>/^[a-z0-9_]/.test(k)).map(([k,v])=>esc(k)+' ×'+num(v)).join(' · ')}</div>`:'';
  // 旧格式预设（weaponPresets/<名>.blk）里是「第 N 个挂点选它的哪个 WeaponPreset」，这里还原出来给人看
  const assigns=(h.assignments&&h.assignments.length)
    ?`<div class="hint" style="margin:var(--sp-1) 0 var(--sp-2)">${h.assignments.map(a=>`挂点 #${a.slot} ← ${esc(wname(a.preset,a.preset))}${a.blks.length>1?' ×'+a.blks.length:''}`).join(' · ')}</div>`:'';
  // 紧凑图标行：每个挂载一个小图标（+数量），点图标 = 替换这个指定位置的挂载（对应游戏挂载界面）
  const iconStrip = items.length
    ? `<span class="hp-icons">${items.map(it=>{
        const ic = it.icon || (it.blk ? it.blk.split('/').pop().replace(/\.blk$/,'') : '');
        const n = it.bullets!=null ? `<b>×${num(it.bullets)}</b>` : '';
        const tip = (it.cnName || it.name || '') + (it.categoryCn ? (' · '+it.categoryCn) : '') + '（点击替换）';
        return `<button class="hp-mini" data-hp-repl-icon="${esc(it.blk||'')}" data-slot="${esc(slotKey)}" data-kind="${esc(h.kind)}" title="${esc(tip)}"><img src="/api/icon/${encodeURIComponent(ic)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">${n}</button>`;
      }).join('')}</span>`
    : `<button class="hp-mini empty" ${h.kind==='slot'?`data-hp-add="${h.index}"`:`data-hp-add-p="${esc(h.name||'')}"`} title="点击给这个空挂点挂载弹药">＋</button>`;
  // 吊舱联动：这些预设需要同时挂某个吊舱（DependentWeaponPreset）
  const depList=(h.presets||[]).filter(p=>p.depends&&p.depends.length);
  const depHint=depList.length
    ? `<div class="hint" style="margin:var(--sp-1) 0">${depList.slice(0,8).map(p=>
        `${esc(p.name)} → 需吊舱 ${esc(p.depends[0].preset||'')}（槽 ${esc(String(p.depends[0].slot))}）`).join(' · ')}</div>`
    : '';
  // 「+ 弹药 / + 挂架 / 删除」放进格子展开后的正文，summary 只留「挂点号 + 图标行」
  const ops = h.kind==='slot'
    ? `<button class="sm" data-hp-add="${h.index}" title="从弹药库选一个弹药，复制武器文件（改名 _user）挂到这个挂点。挂第一个弹药时会自动新建预设编组">+ 弹药</button><button class="sm ghost" data-hp-rack="${h.index}" title="从挂架库选一个复合挂架（container）挂到这个挂点">+ 挂架</button>`
    : `<button class="sm" data-hp-add-p="${esc(h.name||'')}" title="从弹药库选一个弹药挂到这个预设编组">+ 弹药</button><button class="sm ghost" data-hp-rack-p="${esc(h.name||'')}" title="从挂架库选一个复合挂架挂到这个预设编组">+ 挂架</button>`;
  return `<details class="hp-group" data-hp-idx="${esc(h.index==null?h.name:h.index)}">
    <summary class="hp-group-head" title="${esc(labelTip)}">
      <span class="hp-idx">${label}</span>
      ${iconStrip}
    </summary>
    <div class="hp-group-body">
      <div class="hp-slot-label">挂点 ${h.kind==='slot'?('#'+h.index):esc(h.name||'')}</div>
      ${h.reqModification?`<div class="hint" style="margin:var(--sp-1) 0">需改装 ${esc(h.reqModification)}</div>`:''}
      ${(ammoRows||rackRows)?'':'<div class="hint">（无挂载）</div>'}
      ${ammoRows}
      ${rackRows}
      ${assigns}
      ${depHint}
      ${ck}
      <div class="hp-cell-ops">${ops}<button class="sm danger" data-hp-clear="${esc(slotKey)}" data-hp-kind="${esc(h.kind)}" title="删除整个预设编组（含空挂点）。删除后刷新即恢复原状，需点右上角安装才落盘">删除</button></div>
    </div>
  </details>`;
}

export function hardpointsHtml(m,d){
  const hs=m.hardpoints||[];
  const cwCard=`<div class="card"><h3>自制武器 <span class="sub">选母体 → 常规/原子弹 → 改装药与弹道参数</span>
    <button class="sm" onclick="customWeaponDialog()" title="以现有炸弹/火箭为母体复制一件新武器：常规模式可改装药类型/质量/阻力/质量/长度；原子弹模式只改装药并整套换上核爆参数与核弹图标">新建自制武器</button>
    <button class="sm" onclick="eraArmorDecorDialog()" title="${esc(I18N.t('ui.text.10745'))}">${esc(I18N.t('ui.text.10740'))}</button></h3>
    <div class="hint">原子弹参数取自游戏内的真实核弹（B-28）：核弹图标 <code>bombs_heavy_nuke</code>、压力伤害、当量级威力。阻力系数等弹道参数两种模式共用，都可以改。</div></div>`;
  if(!hs.length) return cwCard;
  // 一排横向：按挂点 order（左翼尖 → 右翼尖）排序；order 缺失（旧格式预设）排最后。
  const rows=hs.slice().sort((a,b)=>{
    const oa=(a.order==null?1e9:a.order), ob=(b.order==null?1e9:b.order);
    if(oa!==ob) return oa-ob;
    const ia=(a.index==null?1e9:a.index), ib=(b.index==null?1e9:b.index);
    return ia-ib;
  }).map(hardpointRow).join('');
  return cwCard+`<div class="card"><h3>挂载 · 预设编组 <span class="sub">来源 gamedata/flightmodels/${esc(d.unit)}.blk</span>
      <span class="sp"></span><button class="sm ghost" onclick="rackEditDialog()" title="选一个复合挂架，换它引用的弹药（不校验兼容性）">改挂架</button><button class="sm" data-nest-rack title="${esc(I18N.t('ui.text.10723'))}">${esc(I18N.t('ui.text.10731'))}</button><button class="sm" data-hp-newgroup title="新增一个预设编组（空挂点）">+ 预设编组</button></h3>
    <div class="alert info"><b>综合图</b>：列 = 挂点位置（按 tier 偏移 +7~−7，左翼尖→中线→右翼尖，固定 15 列），行 = 预设编组。
      灰格 = 该机型没有这个位置；绿格 = 空挂点（点它添加）；亮格 = 已挂载（点图标替换，悬停看详情，行首展开看明细）。
      「+ 预设编组」= 新建一整行空编组。</div>
    ${hpMatrixHtml(m)}
    <details class="fold"><summary>俯视 / 正面示意图（可折叠）</summary>
      <div id="hp-map" class="hp-map"></div>
    </details>
    <details class="fold"><summary>按挂点编辑（高级）</summary>
      <div id="hp-list" class="hp-strip">${rows}</div>
    </details>
  </div>`;
}

export function hpSmooth(pts, passes){
  if(!Array.isArray(pts)||pts.length<5) return (pts||[]).map(p=>[+p[0],+p[1]]);
  let arr=pts.map(p=>[+p[0],+p[1]]);
  const n=Math.max(1,Math.min(3,passes||2));
  for(let pass=0;pass<n;pass++){
    const out=[];
    for(let i=0;i<arr.length;i++){
      const a=arr[i], b=arr[(i+1)%arr.length];
      out.push([a[0]*0.75+b[0]*0.25, a[1]*0.75+b[1]*0.25]);
      out.push([a[0]*0.25+b[0]*0.75, a[1]*0.25+b[1]*0.75]);
    }
    arr=out;
  }
  const dedup=[];
  for(const p of arr){
    const q=dedup[dedup.length-1];
    if(!q||Math.hypot(p[0]-q[0],p[1]-q[1])>0.02) dedup.push(p);
  }
  if(dedup.length>3 && Math.hypot(dedup[0][0]-dedup[dedup.length-1][0],
                                dedup[0][1]-dedup[dedup.length-1][1])<=0.02) dedup.pop();
  return dedup.length>=3?dedup:arr;
}

export /* 按当前 k/tx/ty 更新图形变换与钉层（钉/字保持固定像素大小，放大不糊不膨胀） */
function hpApplyView(kind){
  const s=HP_VIEWS[kind];
  const svg=document.querySelector('.hp-svg[data-proj="'+kind+'"]');
  if(!s||!svg) return;
  const shape=svg.querySelector('.hp-shape');
  if(shape) shape.setAttribute('transform',
    'translate('+s.tx.toFixed(2)+','+s.ty.toFixed(2)+') scale('+s.k.toFixed(4)+')');
  const pins=svg.querySelector('.hp-pins');
  if(pins){
    pins.innerHTML=(s.pins||[]).map(p=>{
      const x=s.tx+p.x*s.k, y=s.ty+p.y*s.k;
      const lab=p.label===''?'':`<text x="${x.toFixed(1)}" y="${(y-7).toFixed(1)}" text-anchor="middle" font-size="9.5" fill="${p.bad?'#b42318':'var(--viz-slate)'}">${esc(p.label)}</text>`;
      return `<g class="hp-pin" data-mk="${esc(p.key)}" data-i="${p.i}">
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${p.bad?5.2:4.6}" fill="${p.color}" stroke="var(--viz-white)" stroke-width="1.2"/>${lab}</g>`;
    }).join('');
  }
  const pj=svg.closest('.hp-proj');
  const zv=pj&&pj.querySelector('.hp-zoomv');
  if(zv) zv.textContent=Math.round(s.k*100)+'%';
}

export function hpBindView(kind, svg){
  const st=()=>HP_VIEWS[kind];
  const point=ev=>{
    try{
      const pt=svg.createSVGPoint(); pt.x=ev.clientX; pt.y=ev.clientY;
      const m=svg.getScreenCTM();
      if(!m) return {x:st().W/2, y:st().H/2};
      const q=pt.matrixTransform(m.inverse());
      return {x:q.x, y:q.y};
    }catch(e){ return {x:st().W/2, y:st().H/2}; }
  };
  const zoomAt=(px,py,k2)=>{
    const s=st(); if(!s) return;
    k2=Math.max(0.5,Math.min(8,k2));
    if(Math.abs(k2-s.k)<1e-4) return;
    s.tx=px-(px-s.tx)*(k2/s.k);
    s.ty=py-(py-s.ty)*(k2/s.k);
    s.k=k2; hpApplyView(kind);
  };
  svg.addEventListener('wheel',e=>{
    e.preventDefault();
    const p=point(e);
    zoomAt(p.x,p.y, st().k*Math.exp(-e.deltaY*0.0015));   // 以光标为中心
  },{passive:false});
  let drag=null, moved=0;
  svg.addEventListener('pointerdown',e=>{
    if(e.button!==0) return;
    drag={x:e.clientX,y:e.clientY}; moved=0;
    try{ svg.setPointerCapture(e.pointerId); }catch(_){}
    svg.classList.add('dragging');
  });
  svg.addEventListener('pointermove',e=>{
    if(!drag) return;
    const a=point({clientX:drag.x,clientY:drag.y}), b=point(e);
    const s=st(); if(!s) return;
    s.tx+=b.x-a.x; s.ty+=b.y-a.y;
    moved+=Math.abs(b.x-a.x)*1.0+Math.abs(b.y-a.y)*1.0;
    drag.x=e.clientX; drag.y=e.clientY;
    hpApplyView(kind);
  });
  const end=e=>{
    if(!drag) return;
    drag=null; svg.classList.remove('dragging');
    try{ svg.releasePointerCapture(e.pointerId); }catch(_){}
  };
  svg.addEventListener('pointerup',end);
  svg.addEventListener('pointercancel',end);
  svg.addEventListener('dblclick',e=>{
    e.preventDefault();
    const s=st(), p=point(e);
    if(s.k>=6){ s.k=1; s.tx=0; s.ty=0; hpApplyView(kind); }
    else zoomAt(p.x,p.y, s.k*1.8);
  });
  // 点钉 → 跳到对应预设编组（刚拖动过就不触发）
  svg.addEventListener('click',e=>{
    if(moved>8){ moved=0; return; }
    const pin=e.target.closest?e.target.closest('.hp-pin'):null;
    if(!pin) return;
    const row=document.querySelector(`.hp-group[data-hp-idx="${cssq(pin.dataset.mk)}"]`);
    if(row){
      row.scrollIntoView({block:'center',behavior:'smooth'});
      row.style.outline='2px solid var(--acc)';
      setTimeout(()=>row.style.outline='',1800);
    }
  });
}

export async function renderHardpointMap(unit,hs){
  const box=$('#hp-map');
  if(!box) return;
  box.innerHTML='<div class="hint" style="padding:var(--sp-5)">读取 3D 正投影…</div>';
  let g;
  try{ g=await api('/api/airhardpoints/'+encodeURIComponent(unit)); }
  catch(e){ box.innerHTML='<div class="hint" style="padding:var(--sp-5)">投影加载失败</div>'; return; }
  if(g.error || !g.outline || g.outline.length<3){
    box.innerHTML='<div class="hint" style="padding:var(--sp-5)">该机无轮廓/挂点坐标，退回分组列表。</div>'; return;
  }
  const ms = g.markers || [];
  const color=m=>{const c=(m.items&&m.items[0]&&m.items[0].category)||'';return c.startsWith('missile')?'var(--viz-amber)':(c==='bomb'?'var(--viz-red-deep)':(c==='rocket'?'#0ea5e9':(c==='drop_tank'?'#64748b':'#16a34a')))};
  const maxLen = arr => (arr||[]).reduce((m,it)=>Math.max(m, (it.length||0)), 0);
  const sameSlot = (a,b) => (a.kind==='slot' && b.kind==='slot' && a.index===b.index);
  const conflict = new Set();
  for (let i=0;i<ms.length;i++) for (let j=i+1;j<ms.length;j++) {
    const a=ms[i], b=ms[j];
    const dist = Math.hypot(a.x-b.x, a.z-b.z);
    if (dist < 0.15) continue;
    if (sameSlot(a,b)) continue;
    const la = maxLen(a.items), lb = maxLen(b.items);
    if (la>0 && lb>0 && dist < (la+lb)/2) { conflict.add(i); conflict.add(j); }
  }
  const W=600, H=400, pad=22;
  const bbOf=pts=>{if(!pts||!pts.length)return null;let a=[1e9,1e9,-1e9,-1e9];
    pts.forEach(([x,y])=>{a[0]=Math.min(a[0],x);a[1]=Math.min(a[1],y);a[2]=Math.max(a[2],x);a[3]=Math.max(a[3],y)});
    return [a[2]-a[0],a[3]-a[1]];};
  const tb=bbOf(g.outline), fb=bbOf(g.front);
  // 俯视 outline 是 [[z,x]]（横向 z=翼展、纵向 x=机长），正面 front 是 [[z,y]]（横向 z、纵向 y=高度）。
  // 栅格采样偶尔丢面 → 判为数据不足时直接隐藏并给说明。
  const frontOK = (g.front||[]).length>=12 && !!fb && fb[0] > 0.5 && fb[1] > 0.3;
  const topOK = (g.outline||[]).length>=12 && !!tb && tb[0] > 0.5 && tb[1] > 0.5;
  // 单个投影（ax/ay = 坐标字段名）：返回面板 HTML，并把 {k,tx,ty,pins} 存进 HP_VIEWS
  const build=(kind, outline, ax, ay, title, noOutline)=>{
    const ol = noOutline ? [] : hpSmooth(outline,2);
    if(!noOutline && (!ol || ol.length<3)) return '';
    const all = ol.length ? ol.concat(ms.map(m=>[m[ax], m[ay]])) : ms.map(m=>[m[ax], m[ay]]);
    if(all.length < 2) return '';
    let minX=1e9,maxX=-1e9,minY=1e9,maxY=-1e9;
    all.forEach(([a,b])=>{minX=Math.min(minX,a);maxX=Math.max(maxX,a);minY=Math.min(minY,b);maxY=Math.max(maxY,b);});
    const s=Math.min((W-2*pad)/((maxX-minX)||1),(H-2*pad)/((maxY-minY)||1));
    const cx=(minX+maxX)/2, cy=(minY+maxY)/2;
    // 屏幕 y 向下、世界 y 向上；两个视图的纵轴都取反（俯视让机头朝上、正视让 +y 朝上）
    const toX=v=>pad+(v-cx)*s+(W-2*pad)/2, toY=v=>pad+(cy-v)*s+(H-2*pad)/2;
    const pts=ol.map(([a,b])=>[toX(a),toY(b)]);
    const pins=ms.map((m,i)=>({
      x:toX(m[ax]), y:toY(m[ay]), i,
      key:(m.index==null?m.name:m.index),
      bad:conflict.has(i),
      color:conflict.has(i)?'var(--viz-red-deep)':color(m),
      label:(m.index!=null?String(m.index):(conflict.has(i)?'⚠':'')),
    }));
    HP_VIEWS[kind]={k:1,tx:0,ty:0,pins,W,H};
    const poly=pts.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join(' ');
    return `<div class="hp-proj" data-proj="${kind}">
      <div class="hp-proj-head"><span class="hp-proj-title">${title}${noOutline?'（仅挂点）':''}</span>
        <button type="button" class="sm ghost" data-hpz="out" title="缩小">−</button>
        <button type="button" class="sm ghost" data-hpz="in" title="放大">＋</button>
        <button type="button" class="sm ghost" data-hpz="reset" title="恢复 100%（整机适配）">重置</button>
        <span class="hp-zoomv" title="当前缩放比例">100%</span></div>
      <svg class="hp-svg" data-proj="${kind}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">
        <g class="hp-shape">${pts.length?`<polygon points="${poly}" fill="#e2e8f0" stroke="var(--viz-gray)" stroke-width="1.3"
            stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`:''}
          <line x1="${W/2}" y1="0" x2="${W/2}" y2="${H}" stroke="#cbd5e1" stroke-width="1"
            stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/></g>
        <g class="hp-pins"></g>
      </svg></div>`;
  };
  const notes=[];
  const front = frontOK ? build('front', g.front, 'z','y','正面（机鼻向后看）') : '';
  if(!front) notes.push('该机正面 3D 轮廓数据不足（服务端栅格采样丢失），已隐藏正面');
  const top = topOK ? build('top', g.outline, 'z','x','俯视')
                    : (ms.length ? build('top', [], 'z','x','俯视', true) : '');
  if(!topOK && ms.length) notes.push('该机俯视轮廓数据不足，只显示挂点位置');
  box.innerHTML=`<div class="hp-map-tools"><b>挂点投影</b>
      <span class="hint">滚轮缩放（以光标为中心）· 拖动平移 · 双击放大 · 点圆点跳到对应预设编组</span>
      <span class="sp"></span><span class="hint">轮廓已平滑（服务端 320×320 栅格正投影）</span>
      ${notes.length?`<span class="hint" style="color:var(--color-status-warning)">⚠ ${esc(notes.join('；'))}</span>`:''}</div>
    <div class="hp-views${((front?1:0)+(top?1:0))===1?' single':''}">${front}${top}</div>`+(conflict.size
    ? `<div class="alert" style="margin-top:var(--sp-4)">⚠ <b>挂点冲突</b>：${[...conflict].map(i=>esc(ms[i].index!=null?('挂点 '+ms[i].index):ms[i].name)).join('、')}
       的弹药过长，会压到相邻挂点（红区）——挂载预设里这些挂点应互斥，只挂其中一个。</div>`
    : `<div class="hint" style="margin-top:var(--sp-3)">无挂点冲突（长弹药未压到相邻挂点）</div>`);
  ['front','top'].forEach(kind=>{
    const svg=box.querySelector('.hp-svg[data-proj="'+kind+'"]');
    if(!svg) return;
    hpBindView(kind,svg);
    hpApplyView(kind);
  });
  $$('#hp-map [data-hpz]').forEach(btn=>{
    btn.onclick=e=>{
      e.stopPropagation();
      const pj=btn.closest('.hp-proj');
      const kind=pj&&pj.dataset.proj;
      const s=HP_VIEWS[kind];
      if(!s) return;
      if(btn.dataset.hpz==='reset'){ s.k=1; s.tx=0; s.ty=0; }
      else{
        const k2=Math.max(0.5,Math.min(8, s.k*(btn.dataset.hpz==='in'?1.35:1/1.35)));
        const cx=s.W/2, cy=s.H/2;
        s.tx=cx-(cx-s.tx)*(k2/s.k);
        s.ty=cy-(cy-s.ty)*(k2/s.k);
        s.k=k2;
      }
      hpApplyView(kind);
    };
  });
}

export function bindHardpoints(){
  // 加弹药 / 加挂架 / 换挂架弹 / 编组级按钮：统一改成**事件委托**（绑在 #tabbox 上，只绑一次）。
  // 逐元素 onclick 在矩阵重渲染（新增编组、加挂架、加弹）之后就失效了 → 表现为「点了没反应」。
  const _btb=$('#tabbox');
  if(_btb && !_btb.__hpBtnBound){
    _btb.__hpBtnBound=true;
    _btb.addEventListener('click', async ev=>{
      const el=(ev.target&&ev.target.closest)?ev.target.closest('#tabbox button'):null;
      if(!el||!_btb.contains(el)) return;
      // 本次渲染时已经逐元素绑过的按钮，交给它自己处理，避免同一次点击跑两遍
      if(el.onclick) return;
      const d=el.dataset||{};
      try{
        if(d.hpAdd!=null && d.hpAdd!==''){ newHardpointAmmoDialog(+d.hpAdd); return; }
        if(d.hpRack!=null && d.hpRack!==''){ newRackDialog(+d.hpRack, d.hpRackGroup||''); return; }
        if(d.rackSet){ rackSetAmmoDialog(d.rackSet); return; }
        if(d.hpReplIcon){ replaceAmmoDialog(d.hpReplIcon, d.slot, d.kind); return; }
        if(d.hpRepl){ replaceAmmoDialog(d.hpRepl, d.slot, d.kind||'preset'); return; }
        if(d.repl){ replaceAmmoDialog(d.repl, d.slot, d.kind); return; }
        if(d.hpAddPreset!=null && d.hpAddPreset!==''){ presetAddAmmoDialog(d.hpAddPreset, d.slot); return; }
        if(d.hpAmmoMinus){
          const j=await post('/api/save',{changes:[{kind:'pylon_bullets_delta',unit:curUnit,slotIndex:Number(d.slot),preset:d.preset||'',blk:d.ammo,delta:-1}]});
          if(j.ok){appliedChanges++;updateDirtyBadge();toast('已减少 1 发备弹',4000);reloadAirPayload();}
          else toast('失败：'+esc(j.results?.[0]?.error||j.error),6000);
          return;
        }
        if(d.hpSetAmmo){
          const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:d.hpSetAmmo,ammo:d.ammo,delta:Number(d.delta)||0,slot:d.slot,preset:d.preset}]});
          if(j.ok){appliedChanges++;updateDirtyBadge();toast((Number(d.delta)>0?'已增加':'已移除')+'弹药',4000);reloadAirPayload();}
          else toast('失败：'+esc(j.results?.[0]?.error||j.error));
          return;
        }
        if(d.hpAddMore){
          // fix351：＋1 = 每挂架备弹 +1（Weapon.bullets / 容器 bullets），不新增挂架
          const j=await post('/api/save',{changes:[{kind:'pylon_bullets_delta',unit:curUnit,slotIndex:Number(d.slot),preset:d.preset||'',blk:d.ammo,delta:1}]});
          if(j.ok){appliedChanges++;updateDirtyBadge();toast('已增加 1 发备弹（不新增挂架）',4000);reloadAirPayload();}
          else toast('失败：'+esc(j.results?.[0]?.error||j.error),6000);
          return;
        }
        // 编组级的「+ 弹药 / + 挂架」：后端 hardpoint_add_ammo 只按具体挂点(slotIndex)挂载，
        // 编组级传 null 会「文件复制了但没挂上」，所以这里明确引导到展开明细里按挂点操作。
        if(('hpAddP' in d) || ('hpRackP' in d)){
          toast('先点这个编组行首展开明细，再在具体挂点那一行点「添加 / 加挂架」',7000,true);
          return;
        }
      }catch(e){ toast('操作失败：'+esc((e&&e.message)||e),9000,true); }
    });
  }
  $$('#tabbox button[data-nest-rack]').forEach(btn=>btn.onclick=()=>nestRackDialog());
  $$('#tabbox button[data-hp-newgroup]').forEach(btn=>btn.onclick=async()=>{
    const n=((M.hardpoints||[]).filter(h=>h.kind==='preset').length)+1;
    const name=prompt('新预设编组名称：', 'preset_'+n);
    if(!name || !name.trim()) return;
    const j=await post('/api/save',{changes:[{kind:'preset_group_new',unit:curUnit,name:name.trim()}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast('已新建预设编组 '+esc(name.trim()));reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  // 综合图：点预设名展开/折叠该行的明细。
  // 必须用**事件委托**绑在 #tabbox 上（只绑一次）：矩阵在「新增编组 / 加挂架 / 加弹」后
  // 会整体重渲染，逐元素 onclick 只能绑到当时存在的那些行 —— 重画之后（尤其是用户新建的
  // 编组）就「点了展不开」。委托绑在容器上，重渲染多少次都有效。
  const _tb=$('#tabbox');
  if(_tb && !_tb.__hpExpBound){
    _tb.__hpExpBound=true;
    _tb.addEventListener('click', ev=>{
      const el=(ev.target && ev.target.closest) ? ev.target.closest('[data-hp-expand]') : null;
      if(!el || !_tb.contains(el)) return;
      const tr=el.closest('tr.hp-mx-row');
      if(!tr) return;
      const exp=tr.nextElementSibling;
      if(exp && exp.classList.contains('hp-mx-exp')){
        exp.hidden=!exp.hidden;
        if(!exp.hidden){
          // 矩阵在 max-height:62vh 的滚动框里（.hp-mx-wrap）：展开**最后一行**时明细被挤在
          // 可视区外，看起来就像「点了没反应」。展开后把它滚进视野（block:nearest 不会乱跳）。
          try{ exp.scrollIntoView({block:'nearest'}); }catch(_){/* 老浏览器忽略 */}
        }
      }
    });
  }
  // 综合图：挂载格子悬停卡 + 点击换弹
  const _hpc=$('#hp-card');
  if(_hpc){
    $$('#tabbox .hp-mx-hit').forEach(td=>{
      td.addEventListener('mouseenter',()=>{
        const blk=td.dataset.hpBlk, n=Number(td.dataset.hpN)||1;
        _hpc.innerHTML=hpItemCardHtml(HP_INFO[blk],blk,n);
        _hpc.classList.add('show');
        const r=td.getBoundingClientRect();
        _hpc.style.left=Math.max(4,Math.min(r.right, window.innerWidth-_hpc.offsetWidth-10))+'px';
        _hpc.style.top=(r.bottom+6)+'px';
      });
      td.addEventListener('mouseleave',()=>_hpc.classList.remove('show'));
      td.addEventListener('click',()=>{ const blk=td.dataset.hpBlk; if(blk) replaceAmmoDialog(blk, td.dataset.hpPreset||'', 'preset'); });
    });
  }
  // fix345（1.4）：灰格（该列没有挂点）→ 点击提示，而不是毫无反应
  $$('#tabbox .hp-mx-gray').forEach(td=>td.addEventListener('click',()=>{ toast('该位置没有挂点',3000); }));
  // 综合图：删一枚 / 加一枚（preset_group_set_ammo delta ±1）
  $$('#tabbox button[data-hp-set-ammo]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:btn.dataset.hpSetAmmo,ammo:btn.dataset.ammo,delta:Number(btn.dataset.delta)||0,slot:btn.dataset.slot,preset:btn.dataset.preset}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast((Number(btn.dataset.delta)>0?'已增加':'已移除')+'弹药',4000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  // fix351：矩阵 ＋1/－1 = 每挂架备弹 ±1（Weapon.bullets / 容器 bullets）——不新增挂架
  $$('#tabbox button[data-hp-ammo-minus]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const j=await post('/api/save',{changes:[{kind:'pylon_bullets_delta',unit:curUnit,slotIndex:Number(btn.dataset.slot),preset:btn.dataset.preset||'',blk:btn.dataset.ammo,delta:-1}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast('已减少 1 发备弹',4000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error),6000);
  });
  $$('#tabbox button[data-hp-add-more]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const j=await post('/api/save',{changes:[{kind:'pylon_bullets_delta',unit:curUnit,slotIndex:Number(btn.dataset.slot),preset:btn.dataset.preset||'',blk:btn.dataset.ammo,delta:1}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast('已增加 1 发备弹（不新增挂架）',4000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error),6000);
  });
  // 综合图：空挂点添加（弹弹药库选一个，引用不复制）
  $$('#tabbox [data-hp-add-preset]').forEach(el=>el.onclick=e=>{
    e.stopPropagation();
    presetAddAmmoDialog(el.dataset.hpAddPreset, el.dataset.slot);
  });
  $$('#tabbox button[data-hp-clear]').forEach(btn=>btn.onclick=async()=>{
    const kind=btn.dataset.hpKind;
    const raw=btn.dataset.hpClear;
    const slotIndex=(kind==='slot') ? Number(raw) : null;
    const presetName=(kind==='preset') ? raw : null;
    const hp=(M.hardpoints||[]).find(x=>x.kind===kind && String(x.kind==='slot'?x.index:x.name)===String(raw));
    if(!hp){ toast('找不到这个挂点'); return; }
    const n=(hp.items||[]).length;
    if(!(await window.uiConfirm(n?I18N.t('ui.msg.021',{t1:n}):I18N.t('ui.msg.011')))) return;
    const changes=(hp.items||[]).map(it=>({kind:'hardpoint_remove_ammo',unit:curUnit,blk:it.blk,slotIndex,presetName}));
    if(!changes.length) changes.push({kind:'hardpoint_remove_ammo',unit:curUnit,blk:'',slotIndex,presetName});
    const j=await post('/api/save',{changes});
    if(j.ok){appliedChanges+=changeFieldCount(changes);updateDirtyBadge();toast('已删除预设编组',5000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  $$('#tabbox button[data-hp-del]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const blk=btn.dataset.hpDel;
    if(!blk){ toast('没有可删的挂载'); return; }
    const kind=btn.dataset.hpKind;
    const slotRaw=btn.dataset.hpSlot;
    const slotIndex=(kind==='slot') ? Number(slotRaw) : null;
    const presetName=(kind==='preset') ? slotRaw : null;
    if(!(await window.uiConfirm(I18N.t('ui.msg.012')+blk))) return;
    const j=await post('/api/save',{changes:[{kind:'hardpoint_remove_ammo',unit:curUnit,blk,slotIndex,presetName}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast('已删除 '+esc(blk),5000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  $$('#tabbox button[data-repl]').forEach(btn=>btn.onclick=()=>{
    replaceAmmoDialog(btn.dataset.repl, btn.dataset.slot, btn.dataset.kind);
  });
  // 点「挂点格子」里的炸弹/导弹/挂架小图标 = 替换这个指定位置的挂载（summary 内，防 toggle）
  $$('#tabbox button[data-hp-repl-icon]').forEach(btn=>btn.onclick=e=>{
    e.preventDefault(); e.stopPropagation();
    replaceAmmoDialog(btn.dataset.hpReplIcon, btn.dataset.slot, btn.dataset.kind);
  });
  $$('#tabbox button[data-mod]').forEach(btn=>btn.onclick=()=>{
    modAmmoDialog(btn.dataset.mod);
  });
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window._hpDelBtn = _hpDelBtn;
window._hpChip = _hpChip;
window.rackDragEditorHtml = rackDragEditorHtml;
window.hpTierMeta = hpTierMeta;
window.hpBuildInfo = hpBuildInfo;
window.hpItemName = hpItemName;
window.hpItemIcon = hpItemIcon;
window.hpItemCardHtml = hpItemCardHtml;
window.hpMatrixExpHtml = hpMatrixExpHtml;
window.hpMatrixHtml = hpMatrixHtml;
window.hardpointRow = hardpointRow;
window.hardpointsHtml = hardpointsHtml;
window.hpSmooth = hpSmooth;
window.hpApplyView = hpApplyView;
window.hpBindView = hpBindView;
window.renderHardpointMap = renderHardpointMap;
window.bindHardpoints = bindHardpoints;
window.hpAmmoCount = hpAmmoCount;
