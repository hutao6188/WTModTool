import { reloadAirPayload } from '/js/pages/air.js';

export /* ============================================================================
 * WT 改模工具 · 飞机挂载弹窗（从 pages/air.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/air-dialogs.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore air-dialogs。
 * ========================================================================== */

/* 以下符号自 /js/pages/air.js 原样搬入（顺序与原文一致，便于 diff）。 */

function newHardpointAmmoDialog(slotIndex, groupName){
  const d=M;
  const slotLabel = slotIndex==null ? '（预设挂点）' : slotIndex;
  $('#dlg').innerHTML=`<h3>给挂点 ${esc(String(slotLabel))} 自由挂载弹药</h3>
    <div class="alert info">从<b>全局弹药库</b>选任意导弹/火箭/炸弹 → 复制该武器文件（改名加 <code>_user</code>）→ 挂到挂点。
      ① aces 新增武器文件；② aces 机体 WeaponSlots/weapon_presets 追加预设；③ char wpcost 追加 custom 条目。全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="ha_q" placeholder="搜索弹药名" style="width:260px">
      <span class="hint" id="ha_cnt">读取全局弹药库…</span></div>
    <div id="ha_list" style="max-height:280px;overflow:auto"><div class="hint">读取中…</div></div>
    <div class="kv" style="margin-top:var(--sp-4)">
      <div><label>新 id（留空=源名_user）</label><input id="ha_id" style="width:100%"></div>
    </div>
    <div class="foot"><label class="hint" style="margin-right:auto;display:flex;gap:var(--sp-2);align-items:center"
        title="${esc(I18N.t('ui.text.10929'))}"><input type="checkbox" id="ha_force"> ${esc(I18N.t('ui.text.10928'))}</label>
      <label class="hint" style="display:flex;gap:var(--sp-2);align-items:center" title="${esc(I18N.t('ui.text.10974'))}"><input type="checkbox" id="ha_jettison" checked> ${esc(I18N.t('ui.text.10973'))}</label>
      <button type="button" class="sm ghost" id="ha_fixj" title="${esc(I18N.t('ui.text.10974'))}">${esc(I18N.t('ui.text.10975'))}</button>
      <button class="ghost" data-close>取消</button><button class="primary" id="ha_go" disabled>复制并挂载</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let sel=null, allItems=[];
  const CATS=AMMO_PICK_CATS;          // 吊舱/鱼雷/干扰弹各有自己的抽屉，不再全塞进「炸弹」
  const catOf=(cat,it)=>ammoPickCat(cat,it);
  /* 该挂点尺寸上限（原有弹药的最大长度）：超出→标红 + 弹确认，但**不再禁选**
     （2026-12-10 用户要求：允许选超限挂载 + 提示，穿模自负）。 */
  const _mhSlot=(slotIndex!=null)?((M.hardpoints||[]).find(h=>h.kind==='slot'&&h.index===slotIndex)||null):null;
  const slotMaxLen=_mhSlot?_mhSlot.maxLen:null;
  const forceOn=()=>{ const c=document.getElementById('ha_force'); return !!(c&&c.checked); };
  const jettisonOn=()=>{ const c=document.getElementById('ha_jettison'); return !(c&&!c.checked); };
  const _fixj=document.getElementById('ha_fixj');
  if(_fixj) _fixj.onclick=async()=>{ const j=await post('/api/save',{changes:[{kind:'hardpoint_fix_jettison',unit:curUnit}]}); const r=(j.results||[])[0]||{}; toast(r.ok?((r.count||0)+' 处已补可抛标记'):('失败：'+esc(r.error||j.error))); };
  const overLen=it=>!forceOn() && slotMaxLen!=null && it && it.length!=null && it.length > slotMaxLen*1.02;
  const renderList=()=>{
    const q=($('#ha_q').value||'').trim().toLowerCase();
    const shown=allItems.filter(it=>!q || (it.name||'').toLowerCase().includes(q) || (it.stem||'').toLowerCase().includes(q));
    const boxes=CATS.map(c=>{
      const items=shown.filter(it=>it.cat===c.id);
      // 「玩家自制武器」分类常显，空的时候给一个入口
      if(!items.length){
        if(c.id==='mod') return `<details class="ammo-drawer" open><summary>${c.icon} ${c.cn} <span class="cnt">0 个</span></summary>
          <div class="hint" style="padding:var(--sp-3) var(--sp-4)">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
        return '';
      }
      const rows=items.map(it=>{
        // 尺寸上限：该挂点原有弹药的最大长度 → 超了标红 + 选中时确认（允许，不 disabled）
        const over = overLen(it);
        const st = (it.cat==='mod' && it.mountState)
          ? ` · <b style="color:${Number(it.mounted)>0?'var(--ok)':'var(--bad)'}">${esc(it.mountState)}</b>` : '';
        return `<div class="hp-pick${over?' over':''}"><button class="sm ${sel&&sel.blk===it.blk?'on':''}" data-pick="${esc(it.blk)}"${over?` title="${esc(I18N.t('ui.text.10031'))}"`:''}>${esc(it.name||it.stem)}</button>
          <span class="hint">${esc(it.categoryCn||'')} · ${esc(it.stem||'')}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}${st}${over?` · <b style="color:var(--bad)">${esc(I18N.t('ui.text.10030',{t1:num(slotMaxLen)}))}</b>`:''}</span></div>`;
      }).join('');
      return `<details class="ammo-drawer" ${q?'open':''}>
        <summary>${c.icon} ${c.cn} <span class="cnt">${items.length} 个</span></summary>
        <div class="ammo-shells">${rows}</div></details>`;
    }).join('');
    setHtml('#ha_list', boxes||'<div class="hint">没有匹配的弹药</div>');
    $$('#ha_list details.ammo-drawer').forEach(dt=>{
      dt.querySelector('summary').addEventListener('click',e=>{e.stopPropagation();},true);
    });
    setText('#ha_cnt', `共 ${shown.length} 条`);
    $$('#ha_list button[data-pick]').forEach(b=>b.onclick=async()=>{
      const it=allItems.find(x=>x.blk===b.dataset.pick);
      if(overLen(it) && !forceOn()){
        /* 允许但提示：超限挂载可能穿模，确认后才选中（原生 confirm 不是 DOM → 必须走 I18N.t）；
           勾选「强制挂载」时跳过该提示，直接放行。 */
        if(!(await window.uiConfirm(I18N.t('ui.text.10028',{t1:num(slotMaxLen),t2:num(it.length)})))) return;
      }
      sel=it;
      $$('#ha_list button[data-pick]').forEach(x=>x.classList.toggle('on',x===b));
      $('#ha_go').disabled=!sel;
      warnMountWeight();
    });
  };
  api('/api/ammo-catalog').then(cat=>{
  // 目录结构里既有 {countries:[...]} 也有 {subs:[...]}（炸弹/吊舱是折叠组）。
  // 逐个分组取 countries 会整类漏掉（导弹/炸弹/吊舱全空，AIM-120 就是这样丢的）。
  // 改成通用遍历：凡带 blk 的对象都算一条弹药，结构怎么嵌套都能收全。
  allItems=[]; const seen=new Set();
  const walk=(o,cn)=>{
    if(!o||typeof o!=='object') return;
    if(Array.isArray(o)){ o.forEach(x=>walk(x,cn)); return; }
    if(o.blk){
      const key=String(o.blk).toLowerCase();
      if(key&&!seen.has(key)){
        seen.add(key);
        allItems.push({name:o.name||o.stem||'', stem:o.stem||'', blk:o.blk,
                       categoryCn:o.categoryCn||cn||'',
                       cat:o.mod?'mod':catOf(o.category||o.bulletType,o),
                       length:(o.rocket||{}).length||(o.bomb||{}).length||null,
                       mass:(o.rocket||{}).mass||(o.bomb||{}).mass||null,
                       mounted:o.mounted, mountState:o.mountState});
      }
      return;
    }
    const country=o.country||cn;
    for(const k in o) walk(o[k], country);
  };
  walk(cat.groups||[], '');
  renderList();
}).catch(e=>{setHtml('#ha_list','<div class="alert">弹药库读取失败：'+esc(e.message||e)+'</div>')});
  $('#ha_q').oninput=()=>renderList();
  $('#ha_go').onclick=async()=>{
    if(!sel){toast('先选一个弹药');return}
    const base=(sel.stem||'').replace(/\.blk$/i,'');
    const newId=$('#ha_id').value.trim()||(base+'_user');
    const j=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit:curUnit,blk:sel.blk,newId,slotIndex,force:forceOn(),forceJettison:jettisonOn()}]});
    const r0=(j.results||[])[0]||{};
    if(!j.ok||!r0.ok){ closeDlg(); toast('失败：'+esc(r0.error||j.error)); return; }
    // 从「预设编组」展开明细的「添加 → 自由挂载」进来时会带编组名：挂完必须把它写进该编组，
    // 否则综合图那个格子还是空的、游戏里也选不到（编组定义里没有这条 Weapon{slot,preset}）。
    if(groupName && slotIndex!=null && r0.presetName){
      try{
        await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:groupName,
          ammo:r0.newBlk||sel.blk, slot:slotIndex, preset:r0.presetName, delta:1}]});
      }catch(e){ toast('写进编组异常：'+esc((e&&e.message)||e),12000,true); }
    }
    closeDlg();
    appliedChanges++;updateDirtyBadge();
    toastUnitChange('已挂载 '+esc(newId)+(groupName?('　并加入编组 '+esc(groupName)):''));
    reloadAirPayload();
  };
}

export function presetAddAmmoDialog(presetName, slotIndex){
  // 预设编组的挂载是三件套：slot(挂点 index) + preset(WeaponPreset 名) + ammo(wpcost 弹药 key)。
  // 扁平化的 customKeys 丢了 preset→ammo 的对应关系，所以用后端新增的 customPresets。
  // slotIndex 有值时只列「这个挂点」能挂的弹药（从综合图某个空格子点进来时），
  // 为空时才列全部挂点（从展开视图/编辑区进来）。
  const want = (slotIndex == null || slotIndex === '') ? null : String(slotIndex);
  const rows=[];
  (M.hardpoints||[]).filter(h=>h.kind==='slot' && (want===null || String(h.index)===want)).forEach(h=>{
    // 后端给了富信息（icon/cnName/blk），直接拿来画卡片；没有富信息时退回 customPresets 的裸 key。
    const opts = h.customAmmoOptions || [];
    if (opts.length) {
      opts.forEach(o=>{
        rows.push({slot:h.index, order:h.order, preset:o.preset, ammo:o.ammo, count:o.count,
                   icon:o.icon, cnName:o.cnName, categoryCn:o.categoryCn, blk:o.blk});
      });
    } else {
      const cp=h.customPresets||{};
      Object.keys(cp).forEach(pn=>{
        const ammo=cp[pn]||{};
        Object.keys(ammo).forEach(ak=>{
          rows.push({slot:h.index, order:h.order, preset:pn, ammo:ak, count:ammo[ak], icon:'', cnName:'', categoryCn:'', blk:''});
        });
      });
    }
  });
  if(!rows.length){ toast('该机的挂点没有可用的弹药清单（custom_presets 为空）'); return; }
  rows.sort((a,b)=>(a.order==null?1e9:a.order)-(b.order==null?1e9:b.order)||String(a.preset).localeCompare(String(b.preset)));
  // 标题是拼接句，i18n 的 DOM 扫描会按片段乱翻（日文实测出现「追加追加武装」且「给」没翻），
  // 所以整句走 I18N.t()，并给 h3 加 data-i18n-skip 防止二次翻译。
  const _title = (window.I18N && I18N.t)
      ? ((want !== null)
          ? I18N.t('ui.text.9960', {t1: presetName, t2: String(want)})
          : I18N.t('ui.text.9947', {t1: presetName}))
      : '';
  const _titleFallback = (want !== null)
      ? `给「${presetName}」在挂点 #${want} 添加挂载`
      : `给「${presetName}」添加挂载`;
  $('#dlg').innerHTML=`<h3 data-i18n-skip="1">${esc(_title || _titleFallback)}</h3>
    <div class="alert info">${want!==null?('只列出<b>挂点 #'+esc(want)+'</b> 能挂的弹药。'):''}每一行 = 挂点 + 弹药预设 + wpcost 弹药 key 三件套。挂点按物理顺序（左翼尖 → 右翼尖）排列。</div>
    <div class="toolbar"><input id="pa_q" placeholder="搜索挂点 / 弹药名" style="width:280px"><span class="hint" id="pa_cnt"></span></div>
    <div id="pa_list" style="max-height:340px;overflow:auto"></div>
    <div class="foot">${want!==null?`<button class="ghost" id="pa_free" title="从全局弹药库选任意弹药：复制武器文件（_user）并自动给该挂点补 WeaponPreset">从全局弹药库自由挂载…</button><span class="sp"></span>`:''}<button class="ghost" data-close>取消</button><button class="primary" id="pa_go" disabled>添加</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let sel=null;
  const render=()=>{
    const q=($('#pa_q').value||'').trim().toLowerCase();
    const shown=[];
    rows.forEach((r,i)=>{
      const hay=(String(r.cnName||'')+' '+String(r.preset)+' '+String(r.ammo)+' #'+r.slot).toLowerCase();
      if(!q||hay.includes(q)) shown.push([i,r]);
    });
    const html=shown.map(([i,r])=>{
      const ico = r.icon ? `<img class="hp-pick-ico" src="/api/icon/${encodeURIComponent(r.icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">` : '';
      const sub = [('挂点 #'+r.slot), r.preset, r.ammo].filter(Boolean).join(' · ');
      return `<div class="hp-pick"><button class="sm ${sel===i?'on':''}" data-pa-pick="${i}" title="${esc(r.blk||r.ammo)}">
        ${ico}<span class="hp-pick-main">${esc(r.cnName||r.preset)}</span>${r.count>1?`<span class="hp-pick-cnt">×${r.count}</span>`:''}
      </button><span class="hint">${esc(sub)}</span></div>`;
    }).join('');
    setHtml('#pa_list', html||'<div class="hint">没有匹配项</div>');
    setText('#pa_cnt', `共 ${shown.length} / ${rows.length} 条`);
    $$('#pa_list button[data-pa-pick]').forEach(b=>b.onclick=()=>{
      sel=+b.dataset.paPick;
      $$('#pa_list button[data-pa-pick]').forEach(x=>x.classList.toggle('on',x===b));
      $('#pa_go').disabled=false;
    });
  };
  render();
  $('#pa_q').oninput=render;
  // 本挂点允许的清单里没有想要的弹药时，走旧版的「自由挂载」：
  // 从全局弹药库选任意弹药 → 复制武器文件（_user）→ 自动给该挂点补 WeaponPreset + wpcost custom 条目。
  const _freeBtn = $('#pa_free');
  if (_freeBtn) _freeBtn.onclick = () => {
    const si = (want!=null ? Number(want) : null);
    closeDlg();
    newHardpointAmmoDialog(si, presetName);
  };
  $('#pa_go').onclick=async()=>{
    if(sel==null){ toast('先选一行'); return; }
    const r=rows[sel];
    const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:presetName,
      slot:r.slot, preset:r.preset, ammo:r.ammo, delta:1}]});
    closeDlg();
    if(j.ok){ appliedChanges++; updateDirtyBadge(); toast('已添加 挂点 #'+r.slot+' · '+esc(r.preset)); reloadAirPayload(); }
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}

export function replaceAmmoDialog(oldBlk, slot, kind){
  if(!oldBlk){ toast('缺 oldBlk'); return; }
  $('#dlg').innerHTML=`<h3>替换挂载</h3>
    <div class="alert info">把当前挂载 <code>${esc(oldBlk)}</code> 换成另一个弹药 / 挂架（改 Weapon.blk，不新建预设）。全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="rp_q" placeholder="搜索弹药名" style="width:260px"><span class="hint" id="rp_cnt">读取全局弹药库…</span></div>
    <div id="rp_list" style="max-height:300px;overflow:auto"><div class="hint">读取中…</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="rp_go" disabled>替换</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let sel=null, allItems=[];
  const CATS=AMMO_PICK_CATS;
  const catOf=(cat,it)=>ammoPickCat(cat,it);
  const renderList=()=>{
    const q=($('#rp_q').value||'').trim().toLowerCase();
    const shown=allItems.filter(it=>!q||(it.name||'').toLowerCase().includes(q)||(it.stem||'').toLowerCase().includes(q));
    const boxes=CATS.map(c=>{
      const items=shown.filter(it=>it.cat===c.id);
      // 「玩家自制武器」分类常显，空的时候给一个入口
      if(!items.length){
        if(c.id==='mod') return `<details class="ammo-drawer" open><summary>${c.icon} ${c.cn} <span class="cnt">0 个</span></summary>
          <div class="hint" style="padding:var(--sp-3) var(--sp-4)">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
        return '';
      }
      const rows=items.map(it=>{
        const st2 = (it.cat==='mod' && it.mountState)
          ? ` · <b style="color:${Number(it.mounted)>0?'var(--ok)':'var(--bad)'}">${esc(it.mountState)}</b>` : '';
        return `<div class="hp-pick"><button class="sm ${sel&&sel.blk===it.blk?'on':''}" data-pick="${esc(it.blk)}">${esc(it.name||it.stem)}</button>
          <span class="hint">${esc(it.categoryCn||'')} · ${esc(it.stem||'')}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}${st2}</span></div>`;
      }).join('');
      return `<details class="ammo-drawer" ${q?'open':''}><summary>${c.icon} ${c.cn} <span class="cnt">${items.length} 个</span></summary><div class="ammo-shells">${rows}</div></details>`;
    }).join('');
    setHtml('#rp_list', boxes||'<div class="hint">没有匹配的弹药</div>');
    setText('#rp_cnt', `共 ${shown.length} 条`);
    $$('#rp_list button[data-pick]').forEach(b=>b.onclick=()=>{warnMountWeight();sel=allItems.find(x=>x.blk===b.dataset.pick);$$('#rp_list button[data-pick]').forEach(x=>x.classList.toggle('on',x===b));$('#rp_go').disabled=!sel;});
  };
  api('/api/ammo-catalog').then(cat=>{
    allItems=[];const seen=new Set();
    const _push=it=>{
      const key=(it.blk||it.stem||'').toLowerCase(); if(!key||seen.has(key))return; seen.add(key);
      allItems.push({name:it.name,stem:it.stem,blk:it.blk,categoryCn:it.categoryCn||'',
                     cat:(it.category==='mod')?'mod':catOf(it.category||it.bulletType,it),
                     length:(it.rocket||{}).length||(it.bomb||{}).length||null,
                     mounted:it.mounted, mountState:it.mountState});
    };
    const _walk=o=>{
      if(!o||typeof o!=='object') return;
      if(Array.isArray(o)){ o.forEach(_walk); return; }
      if(o.blk){ _push(o); return; }
      for(const k in o) _walk(o[k]);
    };
    _walk(cat.groups||[]);
    renderList();
  }).catch(e=>{setHtml('#rp_list','<div class="alert">弹药库读取失败：'+esc(e.message||e)+'</div>')});
  $('#rp_q').oninput=()=>renderList();
  $('#rp_go').onclick=async()=>{
    if(!sel){toast('先选一个弹药');return}
    const slotIndex=(kind==='slot') ? Number(slot) : null;
    const presetName=(kind==='preset') ? slot : null;
    const j=await post('/api/save',{changes:[{kind:'hardpoint_replace',unit:curUnit,oldBlk,newBlk:sel.blk,slotIndex,presetName}]});
    closeDlg();
    if(j.ok){appliedChanges++;updateDirtyBadge();toastUnitChange('已替换 → '+esc(sel.name||sel.stem));reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}

export function rackSetAmmoDialog(rackBlk){
  if(!rackBlk){ toast('挂架 blk 为空'); return; }
  $('#dlg').innerHTML=`<h3>修改复合挂架引用的弹药</h3>
    <div class="alert info">改的是挂架文件 <code>${esc(rackBlk)}</code> 的 <code>blk</code> 字段——即挂架引用的弹药（挂架的子集）。
      不是新建预设，是<b>修改</b>。全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="rs_q" placeholder="搜索弹药名" style="width:260px">
      <span class="hint" id="rs_cnt">读取全局弹药库…</span></div>
    <div id="rs_list" style="max-height:300px;overflow:auto"><div class="hint">读取中…</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="rs_go" disabled>修改引用</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let sel=null, allItems=[];
  const CATS=AMMO_PICK_CATS;
  const catOf=(cat,it)=>ammoPickCat(cat,it);
  const renderList=()=>{
    const q=($('#rs_q').value||'').trim().toLowerCase();
    const shown=allItems.filter(it=>!q||(it.name||'').toLowerCase().includes(q)||(it.stem||'').toLowerCase().includes(q));
    const boxes=CATS.map(c=>{
      const items=shown.filter(it=>it.cat===c.id);
      // 「玩家自制武器」分类常显，空的时候给一个入口
      if(!items.length){
        if(c.id==='mod') return `<details class="ammo-drawer" open><summary>${c.icon} ${c.cn} <span class="cnt">0 个</span></summary>
          <div class="hint" style="padding:var(--sp-3) var(--sp-4)">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
        return '';
      }
      const rows=items.map(it=>{
        const st2 = (it.cat==='mod' && it.mountState)
          ? ` · <b style="color:${Number(it.mounted)>0?'var(--ok)':'var(--bad)'}">${esc(it.mountState)}</b>` : '';
        return `<div class="hp-pick"><button class="sm ${sel&&sel.blk===it.blk?'on':''}" data-pick="${esc(it.blk)}">${esc(it.name||it.stem)}</button>
          <span class="hint">${esc(it.categoryCn||'')} · ${esc(it.stem||'')}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}${st2}</span></div>`;
      }).join('');
      return `<details class="ammo-drawer" ${q?'open':''}><summary>${c.icon} ${c.cn} <span class="cnt">${items.length} 个</span></summary><div class="ammo-shells">${rows}</div></details>`;
    }).join('');
    setHtml('#rs_list', boxes||'<div class="hint">没有匹配的弹药</div>');
    setText('#rs_cnt', `共 ${shown.length} 条`);
    $$('#rs_list button[data-pick]').forEach(b=>b.onclick=()=>{warnMountWeight();sel=allItems.find(x=>x.blk===b.dataset.pick);$$('#rs_list button[data-pick]').forEach(x=>x.classList.toggle('on',x===b));$('#rs_go').disabled=!sel;});
  };
  api('/api/ammo-catalog').then(cat=>{
    allItems=[];const seen=new Set();
    const _push=it=>{
      const key=(it.blk||it.stem||'').toLowerCase(); if(!key||seen.has(key))return; seen.add(key);
      allItems.push({name:it.name,stem:it.stem,blk:it.blk,categoryCn:it.categoryCn||'',
                     cat:(it.category==='mod')?'mod':catOf(it.category||it.bulletType,it),
                     length:(it.rocket||{}).length||(it.bomb||{}).length||null,
                     mounted:it.mounted, mountState:it.mountState});
    };
    const _walk=o=>{
      if(!o||typeof o!=='object') return;
      if(Array.isArray(o)){ o.forEach(_walk); return; }
      if(o.blk){ _push(o); return; }
      for(const k in o) _walk(o[k]);
    };
    _walk(cat.groups||[]);
    renderList();
  }).catch(e=>{setHtml('#rs_list','<div class="alert">弹药库读取失败：'+esc(e.message||e)+'</div>')});
  $('#rs_q').oninput=()=>renderList();
  $('#rs_go').onclick=async()=>{
    if(!sel){toast('先选一个弹药');return}
    const j=await post('/api/save',{changes:[{kind:'rack_set_ammo',unit:curUnit,rackBlk:rackBlk,ammoBlk:sel.blk}]});
    closeDlg();
    if(j.ok){appliedChanges++;updateDirtyBadge();toastUnitChange('已改挂架引用 → '+esc(sel.name||sel.stem));reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}

export /* 单独入口「改挂架」：先选一个复合挂架，下一步换它引用的弹药。
   后端 rack_set_ammo 不做兼容性校验；改的是挂架文件本身，同型号挂架全局生效。 */
/* 一键套娃：①选挂架 ②选套娃次数 ③选目标导弹 → 后端 nest_rack 一次做完
   （逐层套容器 + 每挂点独立副本 + 新建编组 + wpcost 登记；不动原厂 default 编组）。 */
async function nestRackDialog(){
  const d=M||{};
  const slots=((d.hardpoints||[]).filter(h=>h.kind==='slot')||[]).map(h=>h.index).filter(x=>x!=null);
  if(!slots.length){ toast(I18N.t('ui.text.10720')); return; }
  let racks=[], rackGroups=[];
  try{
    const lib=await api('/api/rack-library');
    // fix337：保留 /api/rack-library 的 purpose 分组（空空/空地/炸弹/火箭弹巢/其它）给 <optgroup> 用；
    // 旧代码把全部 racks 扁平化后 slice(0,600) → 火箭弹巢（第一个在 815、matra_lr_f4 在 895）根本选不到。
    (lib.groups||[]).forEach(g=>{
      const gr=[];
      (g.subs||[]).forEach(su=>(su.racks||[]).forEach(r=>{racks.push(r); gr.push(r);}));
      if(gr.length) rackGroups.push({id:g.id, cn:g.cn||g.id, count:g.count||gr.length, racks:gr});
    });
  }catch(e){}
  if(!racks.length){ toast(I18N.t('ui.text.10721')); return; }
  if(!AMMO_CAT){ try{ AMMO_CAT=await api('/api/ammo-catalog'); }catch(e){ AMMO_CAT=null; } }
  const ammos=[], seen={};
  const walk=o=>{
    if(!o||typeof o!=='object') return;
    if(Array.isArray(o)){ o.forEach(walk); return; }
    if(o.blk){
      const c=String(o.category||'');
      const bk=String(o.blk), k=bk.toLowerCase();
      // fix337：按 blk（小写归一）去重，避免同一弹药在不同 country/组重复出现。
      if((c==='rocket'||c.startsWith('missile')||c==='guided_bomb') && bk && !seen[k]){
        seen[k]=1; ammos.push(o);
      }
    }
    (o.groups||[]).forEach(walk); (o.countries||[]).forEach(walk); (o.subs||[]).forEach(walk); (o.items||[]).forEach(walk);
  };
  walk(AMMO_CAT||{});
  if(!ammos.length){ toast(I18N.t('ui.text.10733')); return; }
  // fix337：挂架下拉全量（不再 slice(0,600)），按 purpose 分 <optgroup>；显示「名称 · 引用的弹（×N 发）」
  const rackLabel=r=>{const rn=wname(r.blk, r.categoryCn||r.name||r.blk.split('/').pop()); const mn=r.ref&&r.ref.blk?wname(r.ref.blk, r.ref.name||''):''; return `${esc(rn)}${mn?' · '+esc(mn):''}（×${num(r.bullets||1)}）`;};
  const rackOpts=rackGroups.map(g=>`<optgroup label="${esc(g.cn)}（${g.racks.length}）">${g.racks.map(r=>`<option value="${esc(r.blk)}">${rackLabel(r)}</option>`).join('')}</optgroup>`).join('');
  // 弹药下拉全量（不去 slice），按类别分组（group 名用 catalog 的 categoryCn）；R-73 在「空空导弹 AAM」组。
  const ammoGroups=[]; const ammoGi={};
  ammos.forEach(a=>{const ck=String(a.category||'other'); if(!(ck in ammoGi)){ammoGi[ck]=ammoGroups.length; ammoGroups.push({cn:a.categoryCn||ck, items:[]});} ammoGroups[ammoGi[ck]].items.push(a);});
  const ammoOpts=ammoGroups.map(g=>`<optgroup label="${esc(g.cn)}（${g.items.length}）">${g.items.map(a=>`<option value="${esc(a.blk)}">${esc(wname(a.blk,a.name||a.stem||''))}</option>`).join('')}</optgroup>`).join('');
  $('#dlg').innerHTML=`<h3>${esc(I18N.t('ui.text.10723'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10730'))}</div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10724'))}</label>
        <select id="nr_rack" style="width:100%">${rackOpts}</select></div>
      <div><label>${esc(I18N.t('ui.text.10725'))}</label>
        <input id="nr_layers" type="number" min="0" max="5" step="1" value="1"></div>
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10726'))}</label>
        <select id="nr_ammo" style="width:100%">${ammoOpts}</select></div>
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10727'))}</label>
        <input id="nr_group" style="width:100%" placeholder="${esc((curUnit||'unit')+'_nest_1')}"></div>
      <div style="grid-column:1/-1"><label class="rwr-switch"><input type="checkbox" id="nr_all" checked> ${esc(I18N.t('ui.text.10729'))}</label>
        <label style="margin-top:var(--sp-3);display:block">${esc(I18N.t('ui.text.10728'))}</label>
        <input id="nr_slots" style="width:100%;margin-top:var(--sp-2)" placeholder="${esc(slots.join(','))}"></div>
    </div>
    <div class="foot"><button class="ghost" id="nr_clean" title="${esc(I18N.t('ui.text.11051'))}">${esc(I18N.t('ui.text.11050'))}</button><button class="ghost" data-close>取消</button>
      <button class="primary" id="nr_go">${esc(I18N.t('ui.text.10731'))}</button></div>`;
  $('#dlg').classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const all=$('#nr_all'), slotInp=$('#nr_slots');
  const syncAll=()=>{ slotInp.disabled=!!all.checked; if(all.checked) slotInp.value=slots.join(','); };
  all.onchange=syncAll; syncAll();
  $('#nr_layers').oninput=()=>{ const g=$('#nr_group'); if(g && !g.value.trim()) g.placeholder=(curUnit||'unit')+'_nest_'+($('#nr_layers').value||0); };
  // fix296：清理旧版套娃默认命名空间（zz_taowa*）的残留——旧版固定 id 撞车/失败回滚前的遗留，
  // 新方案用编组名当 id 前缀，不会再产生这类条目。
  const cleanBtn=$('#nr_clean');
  if(cleanBtn) cleanBtn.onclick=async()=>{
    if(!(await window.uiConfirm(I18N.t('ui.text.11051')))) return;
    cleanBtn.disabled=true;
    try{
      const j=await post('/api/save',{changes:[{kind:'nest_cleanup'}]});
      const r=(j.results||[])[0]||{};
      if(!j.ok||r.ok===false){ toast(I18N.t('ui.text.11054')+esc(r.error||j.error||''),12000,true); cleanBtn.disabled=false; return; }
      const c=r.cleaned||{};
      appliedChanges++; updateDirtyBadge();
      toast(I18N.t('ui.text.11052',{t1:c.recipesRemoved||0,t2:c.containersRemoved||0,t3:c.groupsRemoved||0,t4:c.mountPresetsRemoved||0})
            +`<br><span class="hint">${esc(r.note||'')}</span>`,16000);
      await reloadAirPayload();
    }catch(e){ toast(I18N.t('ui.text.11054')+esc((e&&e.message)||e),12000,true); cleanBtn.disabled=false; }
  };
  $('#nr_go').onclick=async()=>{
    const rackBlk=$('#nr_rack').value, ammoBlk=$('#nr_ammo').value;
    const layers=parseInt($('#nr_layers').value||'0',10)||0;
    if(layers<0||layers>5){ toast(I18N.t('ui.text.10734')); return; }
    let picked=slots;
    if(!all.checked){
      picked=String(slotInp.value||'').split(/[,\s]+/).map(x=>parseInt(x,10)).filter(x=>!isNaN(x)&&slots.includes(x));
      if(!picked.length){ toast(I18N.t('ui.text.10735')); return; }
    }
    // 留空 = 交给后端默认 <载具>_nest_<次数>（不再固定 zz_taowa_<次数>）
    const groupName=($('#nr_group').value||'').trim();
    const btn=$('#nr_go'); btn.disabled=true;
    try{
      const j=await post('/api/save',{changes:[{kind:'nest_rack',unit:curUnit,rackBlk,ammoBlk,layers,slots:picked,groupName}]});
      const r=(j.results||[])[0]||{};
      if(!j.ok||r.ok===false){ toast(I18N.t('ui.text.10736')+esc(r.error||j.error||''),12000,true); btn.disabled=false; return; }
      appliedChanges++;
      closeDlg();
      const _ren=r.renamed?`<br><span class="hint">${esc(I18N.t('ui.text.11053'))}</span>`:'';
      const _skip=(r.skippedSlots&&r.skippedSlots.length)?`<br><span class="hint">${esc(I18N.t('ui.text.11055',{t1:r.skippedSlots.join(',')}))}</span>`:'';
      toast(I18N.t('ui.text.10722',{t1:r.group||groupName,t2:r.perSlotTotal||0,t3:(r.mounted||[]).length,t4:r.total||0})+_ren+_skip,14000);
      await reloadAirPayload();
    }catch(e){ toast(I18N.t('ui.text.10736')+esc((e&&e.message)||e),12000,true); btn.disabled=false; }
  };
}

export /* 爆反装饰装甲：把装饰品（attachable）的 DamageParts 换成真 ERA 防护字段，
   并注册进 attachable.blk + lang（后端 kind era_armor_decor）。
   「一次贴 N 块」用于绕开客户端 8 槽上限（native get_max_num_attachables_slots，脚本改不动）。 */
async function eraArmorDecorDialog(){
  let items = [];
  try{
    const j = await api('/api/attachables');
    items = (j && j.items) || [];
  }catch(e){}
  if(!items.length){ toast(I18N.t('ui.text.10749')); return; }
  // 优先列「其它/装饰类」的、以及名字里带 era/armor 的
  const pref = items.filter(x => /era|armor|reactive/i.test(x.id) || x.category === 'other');
  const list = (pref.length ? pref : items).slice(0, 400);
  const opts = list.map(x => `<option value="${esc(x.id)}"${x.id === 'decor_era_kontakt_1' ? ' selected' : ''}>${esc(x.id)}（limit ${x.limit ?? '—'}${x.hideUntilUnlocked ? ' · 未解锁' : ''}）</option>`).join('');
  $('#dlg').innerHTML = `<h3>${esc(I18N.t('ui.text.10740'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10745'))}</div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10741'))}</label>
        <select id="ed_src" style="width:100%">${opts}</select></div>
      <div><label>${esc(I18N.t('ui.text.10742'))}</label>
        <input id="ed_multi" type="number" min="1" max="64" step="1" value="3"></div>
      <div><label>${esc(I18N.t('ui.text.10744'))}</label>
        <input id="ed_limit" type="number" min="1" step="1" value="30"></div>
      <div style="grid-column:1/-1"><label>${esc(I18N.t('ui.text.10743'))}</label>
        <input id="ed_label" style="width:100%" value="ERA Kontakt-1 (armored)"></div>
      <div><label>KE mm</label><input id="ed_ke" value="120"></div>
      <div><label>CE mm</label><input id="ed_ce" value="450"></div>
      <div><label>hp</label><input id="ed_hp" value="250"></div>
      <div><label>mass kg</label><input id="ed_mass" value="45"></div>
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="ed_go">${esc(I18N.t('ui.text.10746'))}</button></div>`;
  $('#dlg').classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b => b.onclick = closeDlg);
  $('#ed_go').onclick = async () => {
    const src = $('#ed_src').value;
    const multi = parseInt($('#ed_multi').value || '1', 10) || 1;
    const limit = parseInt($('#ed_limit').value || '30', 10) || 30;
    const label = ($('#ed_label').value || '').trim() || 'ERA Kontakt-1 (armored)';
    const numOr = (id, dft) => { const v = parseFloat($('#' + id).value); return isNaN(v) ? dft : v; };
    const btn = $('#ed_go'); btn.disabled = true;
    try{
      const j = await post('/api/save', {changes: [{
        kind: 'era_armor_decor', unit: curUnit, srcId: src, multi, limit, label,
        ke: numOr('ed_ke', 120), ce: numOr('ed_ce', 450),
        hp: numOr('ed_hp', 250), mass: numOr('ed_mass', 45)
      }]});
      const r = (j.results || [])[0] || {};
      if(!j.ok || r.ok === false){
        toast(I18N.t('ui.text.10748') + esc(r.error || j.error || ''), 12000, true);
        btn.disabled = false; return;
      }
      appliedChanges++;
      closeDlg();
      toast(I18N.t('ui.text.10747', {t1: r.newId || src + '_armor', t2: r.multi || multi, t3: label}), 16000);
      try{ await reloadAmmo(); }catch(e){}
    }catch(e){
      toast(I18N.t('ui.text.10748') + esc((e && e.message) || e), 12000, true);
      btn.disabled = false;
    }
  };
}

export async function rackEditDialog(){
  $('#dlg').innerHTML=`<h3>改挂架 · 换挂架上的弹药</h3>
    <div class="alert info">选一个复合挂架（<code>gamedata/weapons/containers/*.blk</code>）→ 下一步选它要挂的弹药。
      <b>不做兼容性校验</b>（想挂什么都行）；改的是<b>挂架文件本身</b>，同型号挂架全局生效。只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="cwr_q" placeholder="搜索挂架名 / 当前引用武器" style="width:280px">
      <span class="hint" id="cwr_cnt"></span></div>
    <div id="cwr_list" style="max-height:340px;overflow:auto"><div class="hint">读取挂架库…</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="cwr_go" disabled>下一步：换弹药</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  let racks=[], sel=null;
  const render=()=>{
    const q=($('#cwr_q').value||'').trim().toLowerCase();
    const shown=racks.filter(r=>!q
      || String(r.blk||'').toLowerCase().includes(q)
      || String(r.name||'').toLowerCase().includes(q)
      || String((r.ref&&r.ref.blk)||'').toLowerCase().includes(q));
    const html=shown.map(r=>{
      const cur=(r.ref&&r.ref.blk)?(wname(r.ref.blk,r.ref.blk)||String(r.ref.blk).split('/').pop()):'（未引用）';
      return `<div class="hp-pick"><button class="sm ${sel===r?'on':''}" data-cwr-pick="${racks.indexOf(r)}" title="${esc(r.blk||'')}">${esc(wname(r.name,r.name))}</button>
        <span class="hint">×${num(r.bullets)} · 现引用 ${esc(cur)}</span></div>`;
    }).join('');
    setHtml('#cwr_list', html||'<div class="hint">没有匹配的挂架</div>');
    setText('#cwr_cnt', `共 ${shown.length} / ${racks.length} 个挂架`);
    $$('#cwr_list button[data-cwr-pick]').forEach(b=>b.onclick=()=>{
      sel=racks[+b.dataset.cwrPick];
      $$('#cwr_list button[data-cwr-pick]').forEach(x=>x.classList.toggle('on',x===b));
      $('#cwr_go').disabled=false;
    });
  };
  try{
    const lib=await api('/api/rack-library');
    racks=[];
    (lib.groups||[]).forEach(g=>(g.subs||[]).forEach(s=>(s.racks||[]).forEach(r=>racks.push(r))));
  }catch(e){
    setHtml('#cwr_list','<div class="alert">挂架库读取失败：'+esc(e.message||e)+'</div>');
    return;
  }
  render();
  $('#cwr_q').oninput=render;
  $('#cwr_go').onclick=()=>{
    if(!sel){ toast('先选一个挂架'); return; }
    const _blk=sel.blk;
    closeDlg();
    // 第二步复用「修改复合挂架引用的弹药」那个弹窗（它本来就不做兼容性校验）
    rackSetAmmoDialog(_blk);
  };
}

export /* 「修改」：原地弹窗显示该弹药的编辑器（导弹 / 炸弹），应用时只收集本弹窗里的输入 */
async function modAmmoDialog(blk){
  if(!blk){ toast('缺 blk'); return; }
  let w=null;
  const stem=(blk.split('/').pop()||'').replace(/\.blk$/i,'').toLowerCase();
  try{
    const m=await api('/api/ammo/'+encodeURIComponent(curUnit));
    const ws=(m&&!m.error)?(m.weapons||[]):[];
    w=ws.find(x=>(x.path||'').toLowerCase()===blk.toLowerCase())
      ||ws.find(x=>((x.path||'').split('/').pop()||'').replace(/\.blk$/i,'').toLowerCase()===stem)
      ||null;
  }catch(e){}
  if(!w){
    $('#dlg').innerHTML=`<h3>修改弹药参数</h3>
      <div class="alert">找不到 <code>${esc(blk)}</code> 的完整参数（可能是刚挂的新文件，或属于其它载具）。
        可到「弹药」页找到它再改。</div>
      <div class="foot"><button class="ghost" data-close>关闭</button></div>`;
    $('#dlg').classList.add('open');$('#mask').classList.add('open');
    $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
    return;
  }
  const isBomb=!!w.bomb&&!w.rocket;
  $('#dlg').innerHTML=`<h3>修改弹药参数 · <span class="mono">${esc(blk)}</span></h3>
    <div class="alert info">改的是武器文件本身（同型号共享）。点「应用修改」只写进内存，装机才落盘。</div>
    <div id="mod_body">${isBomb?bombEditorHtml(w):missileEditorHtml(w)}</div>
    <div class="foot"><button class="ghost" data-close>关闭</button><button class="primary" id="mod_go">应用修改</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  $('#mod_go').onclick=async()=>{
    const ch=[];
    const rk={};
    $$('#mod_body input[data-rk], #mod_body select[data-rk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      rk[inp.dataset.blk]=rk[inp.dataset.blk]||{kind:'rocket',blk:inp.dataset.blk,fields:{}};
      rk[inp.dataset.blk].fields[inp.dataset.rk]=inp.value;
    });
    Object.values(rk).forEach(x=>ch.push({...x,unit:curUnit}));
    const bk={};
    $$('#mod_body input[data-bk], #mod_body select[data-bk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      bk[inp.dataset.blk]=bk[inp.dataset.blk]||{kind:'bomb',blk:inp.dataset.blk,fields:{}};
      bk[inp.dataset.blk].fields[inp.dataset.bk]=inp.value;
    });
    Object.values(bk).forEach(x=>ch.push({...x,unit:curUnit}));
    if(!ch.length){ toast('没有改动'); return; }
    const j=await post('/api/save',{changes:ch});
    closeDlg();
    if(j.ok){appliedChanges+=changeFieldCount(ch);updateDirtyBadge();toast('已应用 '+changeFieldCount(ch)+' 项修改',5000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}

export function newRackDialog(slotIndex, groupName){
  const slotLabel = slotIndex==null ? '（预设挂点）' : slotIndex;
  $('#dlg').innerHTML=`<h3>给挂点 ${esc(String(slotLabel))} 新增复合挂架</h3>
    <div class="alert info">从挂架库（<code>gamedata/weapons/containers/*.blk</code>）选一个容器 →
      复制容器文件（改名 <code>_user</code>）→ 挂到挂点 ${esc(String(slotLabel))}。
      被引用的原版炸弹/导弹<b>不复制</b>（保持引用）；挂架阻力 dragCx 在挂点视图里另行编辑。
      全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="rk_q" placeholder="搜索挂架名 / 引用武器" style="width:280px">
      <span class="hint" id="rk_total"></span></div>
    <div id="rk_groups"><div class="hint">正在同步数据中…（首次需解析游戏数据，之后秒开）</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="rk_go" disabled>创建并挂载</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');
  const state={lib:null, sel:null};
  const renderSel=()=>{
    const r=state.sel;
    $('#rk_go').disabled=!r;
  };
  const loadRacks=async(retry)=>{
    $('#rk_groups').innerHTML='<div class="hint">正在同步数据中…（首次需解析游戏数据，之后秒开）</div>';
    let lib;
    try{ lib=await api('/api/rack-library'); }
    catch(e){
      $('#rk_groups').innerHTML='<div class="alert">挂架库读取失败：'+esc(e.message||e)+
        ' <button class="sm" id="rk_retry">重试</button></div>';
      const rb=$('#rk_retry'); if(rb) rb.onclick=()=>loadRacks();
      return;
    }
    state.lib=lib;
    if(lib.error){
      $('#rk_groups').innerHTML='<div class="alert">'+esc(lib.error)+
        ' <button class="sm" id="rk_retry">重试</button></div>';
      const rb=$('#rk_retry'); if(rb) rb.onclick=()=>loadRacks();
      return;
    }
    if($('#rk_total')) $('#rk_total').textContent='共 '+(lib.total??0)+' 个挂架';
    const rackChip=r=>{
      const refCn = r.ref && r.ref.blk ? (wname(r.ref.blk, '') || r.ref.name || '') : '';
      const cnLabel = refCn ? `${refCn}${r.bullets?(' ×'+num(r.bullets)):''}` : '';
      const showName = cnLabel || wname(r.name, r.name);
      // 挂架/吊舱图标：服务端按「引用弹药 iconType → 挂架类型通用图标」补好了，取不到就是占位图
      const rico = r.icon || (r.ref&&r.ref.icon) || 'weap_pod';
      return `<button class="chip amchip rkchip" data-rack="${esc(JSON.stringify(r))}"
      title="${esc(r.mesh||'')} · ×${num(r.bullets)} · 挂架dragCx ${r.dragCx!=null?num(r.dragCx):'—'} · 引用 ${esc(r.ref&&r.ref.blk||'')}（dragCx ${(r.ref&&r.ref.dragCx!=null)?num(r.ref.dragCx):'—'}）">
      <img class="hp-ico" src="/api/icon/${encodeURIComponent(rico)}" loading="lazy" alt=""
        onerror="this.style.visibility='hidden'">${esc(showName)}</button>`;
    };
    const groups=(lib.groups||[]).map(g=>{
      const subs=(g.subs||[]).map(s=>{
        const racks=(s.racks||[]).map(rackChip).join('');
        return `<details class="ammo-drawer rk-sub ${esc(s.id)}" open>
          <summary>${esc(s.cn)} <span class="cnt">${s.count} 个</span></summary>
          <div class="ammo-shells">${racks||'<span class="hint">（无）</span>'}</div></details>`;
      }).join('');
      return `<details class="ammo-drawer rk-purpose ${esc(g.id)}" ${g.id!=='other'?'open':''}>
        <summary>${esc(g.cn)} <span class="cnt">${g.count} 个</span></summary>
        <div class="ammo-shells">${subs||'<span class="hint">（无）</span>'}</div></details>`;
    }).join('');
    $('#rk_groups').innerHTML=groups||'<div class="hint">挂架库为空</div>';
    $$('#rk_groups .rkchip').forEach(b=>b.onclick=()=>{
      state.sel=JSON.parse(b.dataset.rack);
      $$('#rk_groups .rkchip').forEach(x=>x.classList.toggle('on',x===b));
      renderSel();
    });
  };
  loadRacks();
  $('#rk_q').oninput=()=>{
    const q=$('#rk_q').value.trim().toLowerCase();
    $$('#rk_groups .rkchip').forEach(b=>{b.style.display=(!q||b.dataset.rack.toLowerCase().includes(q))?'':'none'});
    // 搜索后隐藏空的小类/大类
    $$('#rk_groups .rk-sub, #rk_groups .rk-purpose').forEach(d=>{
      const vis=[...d.querySelectorAll('.rkchip')].some(b=>b.style.display!=='none');
      d.style.display=vis?'':'none';
    });
  };
  $('#rk_go').onclick=async()=>{
    const r=state.sel; if(!r){toast('先选一个挂架');return}
    const newId=r.name+'_user';
    const j=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit:curUnit,blk:r.blk,newId,slotIndex,forceJettison:jettisonOn()}]});
    const res=(j.results||[])[0]||{};
    if(!j.ok||!res.ok){ closeDlg(); toast('失败：'+esc(res.error||j.error)); return; }
    // 关键：hardpoint_add_ammo 只往挂点塞 slot 级 WeaponPreset，不写进任何「预设编组」——
    // 那样综合图那个格子还是空的、游戏里也选不到这一发。从编组展开明细点进来的（带 groupName）
    // 就顺手把它加进该编组，这样工具里立刻能看到预览。
    if(groupName && slotIndex!=null){
      const _nid=String(res.presetName||res.newId||newId);
      const newBlk=String(r.blk).replace(/\/[^/]+$/, '/'+_nid+'.blk');
      try{
        const j2=await post('/api/save',{changes:[
          {kind:'preset_group_set_ammo',unit:curUnit,name:groupName,ammo:newBlk,delta:1,slot:slotIndex,preset:_nid},
          {kind:'preset_group_link',unit:curUnit,group:groupName,slot:slotIndex,preset:_nid}
        ]});
        const _bad=(j2.results||[]).find(x=>x && x.ok===false);
        if(!j2.ok||_bad) toast('已挂到挂点，但写进编组失败：'+esc((_bad&&_bad.error)||j2.error||'未知原因'),14000,true);
      }catch(e){ toast('写进编组异常：'+esc((e&&e.message)||e),14000,true); }
    }
    closeDlg();
    appliedChanges++;updateDirtyBadge();
    toastUnitChange('已挂载 '+esc(newId)+(groupName?('　并加入编组 '+esc(groupName)):''));
    reloadAirPayload();
  };
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.newHardpointAmmoDialog = newHardpointAmmoDialog;
window.presetAddAmmoDialog = presetAddAmmoDialog;
window.replaceAmmoDialog = replaceAmmoDialog;
window.rackSetAmmoDialog = rackSetAmmoDialog;
window.nestRackDialog = nestRackDialog;
window.eraArmorDecorDialog = eraArmorDecorDialog;
window.rackEditDialog = rackEditDialog;
window.modAmmoDialog = modAmmoDialog;
window.newRackDialog = newRackDialog;
