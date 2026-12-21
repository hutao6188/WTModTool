import { torpedoReadonlyHtml, flushAmmoEdits } from '/js/pages/ammo-catalog.js';

export function ammoBeltUsable(b){
  if(!b) return true;
  if(b.kind==='default') return true;
  if(!b.id || String(b.id)==='<default>') return true;
  return b.registered===true || !!b.mod;
}

export /* 只有「有改装解锁树的炮」才做这个区分：机枪/机炮的弹种节本来就不在改装列表里，
   一律显示，避免把本来就在用的弹链藏起来。 */
function ammoGunHasModTree(w){
  return ((w&&w.belts)||[]).filter(b=>!!b.mod).length>=2;
}

export function ammoBeltShared(w,b){
  return ammoGunHasModTree(w) && !ammoBeltUsable(b);
}

export function ammoBeltStats(d){
  let shown=0, extra=0;
  for(const w of (d&&d.weapons)||[]){
    for(const b of (w.belts||[])){
      if(ammoBeltShared(w,b)) extra++; else shown++;
    }
  }
  return {shown, extra, total: shown+extra};
}

export /* ---- 待发弹药（首发弹架）/ 弹匣容量（自动装弹机）：ammoStowages 各格 count 之和 ---- */
function stowageCardHtml(d){
  const rows=(d&&d.stowages)||[];
  const pick=rows.filter(s=>s.firstStage||s.autoLoad);
  if(!pick.length) return '';
  const fld=(s,label)=>`<div><label>${esc(label)} <span class="hint">(${s.slots} 格 · ${esc(s.stow)}/${esc(s.group)})</span></label>
      <input data-stow="${esc(s.stow)}|${esc(s.group)}" data-slots="${s.slots}" value="${num(s.total)}" data-orig="${num(s.total)}"></div>`;
  const ready=pick.filter(s=>s.firstStage).map(s=>fld(s,I18N.t('ui.text.10943'))).join('');
  const mag=pick.filter(s=>s.autoLoad).map(s=>fld(s,I18N.t('ui.text.10944'))).join('');
  return `<div class="card"><h3>${esc(I18N.t('ui.text.10947'))} <span class="sub">ammoStowages（首发弹架 firstStage / 自动装弹机 autoLoad）</span></h3>
    <div class="alert info">${esc(I18N.t('ui.text.10945'))}</div>
    <div class="kv">${ready}${mag}</div>
    <div class="hint">${esc(I18N.t('ui.text.10946'))}</div></div>`;
}

export function renderAmmo(){
  if(!curUnit){ $('#tabbox').innerHTML='<div class="hint">未选载具</div>'; return; }
  // B2：M 缓存可能属于上一台车（切车时的慢响应回填）→ 先丢掉，别拿它渲染本车
  if(M && M.unit && String(M.unit)!==String(curUnit)) M=null;
  if(!M){
    const _uid=curUnit, _seq=_openSeq;
    $('#tabbox').innerHTML='<div class="hint">读取弹药中…</div>';
    api('/api/ammo/'+encodeURIComponent(_uid)).then(m=>{
      if(_seq!==_openSeq || curUnit!==_uid) return;      // 期间已切走 → 丢弃慢响应
      if(!m || m.error){$('#tabbox').innerHTML='<div class="alert">'+esc((m&&m.error)||'读取失败')+'</div>';return}
      if(m.unit && String(m.unit)!==String(curUnit)) return;
      M=m;renderAmmo();
    }).catch(e=>{ if(_seq!==_openSeq||curUnit!==_uid) return; toast('弹药读取失败：'+esc((e&&e.message)||e),8000,true); });
    return;
  }
  const d=M;
  const nMissile=d.weapons.filter(w=>w.rocket||w.bomb).length;
  /* 共享炮文件（如 122mm_D25T_user_cannon.blk）里带着同类炮的全部弹种，
     但一辆车游戏里能用哪些，由载具 blk 的 modifications 决定（API 已给每条弹链标 mod/registered）。
     默认只显示「本车有的」，其余收起来（可勾选查看），避免 IS-2 显示出 3BM7/3BK10 这种它没有的弹。 */
  const beltStats=ammoBeltStats(d);
  /* ① 制导方式 → 前置部件：驾束/激光半主动要激光照射器、雷达弹要雷达、红外弹要 IRST/热成像。
     这里先按每门炮的 guidance 列表**标注需求**（黄字），再异步查 /api/devices 把「本车未装」标红。 */
  const _gdNeeds=(g)=>{
    const m={激光:'laser_range_finder',半主动雷达:'radar',主动雷达:'radar',红外:'thermal'};
    const out=[];
    (g||[]).forEach(k=>{const v=m[k]; if(v&&!out.includes(v)) out.push(v);});
    return out;
  };
  const head=`<div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)} · ${esc(d.kind)} · wpcost ${esc(d.wpcostKey||'—')}</span>
    <span class="tag">武器 ${d.weapons.length}</span>
    <button class="sm" id="btnDarts2" title="${esc(I18N.t('ui.text.10610'))}"
      onclick="(()=>{const c=document.getElementById('dartCard'); if(c){c.scrollIntoView({behavior:'smooth',block:'start'}); c.classList.add('pulse'); setTimeout(()=>c.classList.remove('pulse'),1200);} else toast(I18N.t('ui.text.10616'));})()">${esc(I18N.t('ui.text.10610'))}</button>
    ${nMissile?`<span class="tag mis">导弹/炸弹 ${nMissile}</span>`:''}
    <span class="tag" id="ammoBeltCnt" title="本车游戏里实际能用的弹链数（默认弹链 + 本车改装列表里有的弹种）；勾上「显示本车没有的弹种」后把额外那些也计进来">弹链 ${AMMO_SHOW_SHARED?beltStats.total:beltStats.shown}</span>
    ${beltStats.extra?`<span class="tag bad" id="ammoBeltMore" title="这些弹链只存在于共享的炮文件里，本车 blk 的 modifications 没有它们 —— 游戏内用不到。勾下面的勾可以显示/编辑">另有 ${beltStats.extra} 个本车没有</span>`:''}
    <span class="sp"></span>
    ${beltStats.extra?`<label class="ammo-shared-toggle" title="共享炮文件里带着同类炮的全部弹种；勾上可显示/编辑本车游戏内用不到的弹种（改动仍会写进共享炮文件，会影响所有用这门炮的车）"><input type="checkbox" id="cbShowShared" ${AMMO_SHOW_SHARED?'checked':''}> 显示本车没有的弹种</label>`:''}
    <button class="sm" id="btnAmmoDist" title="按门设定携弹量，或填该枪炮的总备弹量后均分（不能整除时自动上调到最近的整除值并提示）">总备弹分配</button>
    <button class="sm" onclick="customWeaponDialog()" title="玩家自制武器：选母体武器，常规/原子弹模式，改装药与弹道参数">自制武器</button>
    <button class="sm" id="btnExplosives" title="gamedata/damage_model/explosive.blk → explosiveTypes/<装药>/strengthEquivalent（相对 TNT 强度，全局表，改一处影响所有用该装药的弹药）">装药能量密度（全局）</button></h3>
    <div class="alert warn" style="font-weight:600">${esc(I18N.t('ui.text.10940'))}</div>
    ${(d.effectMods&&d.effectMods.length)?`<div class="alert warn">${esc(I18N.t('ui.text.10954',{t1:d.effectMods.length,t2:d.effectMods.join('、')}))}</div>`:''}
    <div class="alert info">弹链 = 炮文件里的一个顶层 section（地面/舰炮）或顶层 <code>bullet</code> 列表（飞机机炮）；
      导弹/炸弹走 <code>rocket</code>/<code>bomb</code> 块。<b>弹巢容量</b> = 各发 <code>bulletCount</code> 之和。
      <b>坦克/舰船「总弹量」（游戏里能带多少发）= 载具 blk 的 <code>commonWeapons/Weapon/bullets</code></b>，
      就在下面武器卡片的「总弹量（本车携弹）」里改；炮文件的 <code>weapon.bullets</code> 对地面炮是 -1 占位，不参与计数。
      弹链旁的「补给 ammoCount/maxCount」是 <code>char/wpcost</code> 的改装/补给经济口径（每次购买发数 / 补给库上限），
      <b>改它不会改携弹量</b>。炮文件是<b>多车共用</b>的：本车改装列表（<code>modifications</code>）里没有的弹种游戏内用不到，默认不显示。</div>
      <div class="am-tools" style="margin-top:var(--sp-4);display:flex;gap:var(--sp-3);flex-wrap:wrap;align-items:center">
        <button class="sm primary" id="amBtnAdd" title="${esc(I18N.t('ui.text.10617'))}">${esc(I18N.t('ui.text.10618'))}</button>
        <button class="sm" id="amBtnBeltDel" title="${esc(I18N.t('ui.text.10619'))}">${esc(I18N.t('ui.text.10620'))}</button>
        <button class="sm" id="amBtnMag" title="${esc(I18N.t('ui.text.10621'))}">${esc(I18N.t('ui.text.10622'))}</button>
        <button class="sm" id="amBtnDart" title="${esc(I18N.t('ui.text.10610'))}">${esc(I18N.t('ui.text.10610'))}</button>
        <span class="hint" id="amDirty"></span>
      </div></div>`;

  $('#tabbox').innerHTML=head+stowageCardHtml(d)+dartBlockHtml(d)+ammoWeaponCards(d)+
    `<div class="card"><h3>添加弹药</h3>
      <div class="alert info">按<b>弹种分类</b>（AP 穿甲 / HE 爆破）从全局弹药库选原版弹 → 复制改名挂到本车某门炮的弹链；
        或「自定义」自由编辑字段（弹速/装药/后坐力/破片…）。裸 <code>{}</code> 拼的节点会被序列化器静默丢弃，所以只能复制。</div>
      <button id="btnAddAmmo" class="primary">添加弹药（按弹种分类）</button>
      <button id="btnNew" class="ghost">从本车弹链复制（旧方式）</button></div>`;
  $('#tabbox').classList.toggle('show-shared', !!AMMO_SHOW_SHARED);
  bindAmmo();
  bindDarts();
  /* ⑤ 高频操作条绑定：加弹 / 删弹链 / 改弹匣 / 钢针 一步可达；右边实时显示「未装机」状态 */
  const _jump=(sel,emptyMsg)=>{
    const el=document.querySelector(sel);
    if(el){ el.scrollIntoView({behavior:'smooth',block:'center'}); if(el.focus) try{el.focus()}catch(e){} }
    else toast(emptyMsg,8000);
  };
  const bAdd=$('#amBtnAdd'); if(bAdd) bAdd.onclick=()=>{ const el=$('#btnAddAmmo'); if(el&&el.click) el.click(); else toast(I18N.t('ui.text.10623'),8000); };
  const bBD=$('#amBtnBeltDel'); if(bBD) bBD.onclick=()=>_jump('[data-belt-del]', I18N.t('ui.text.10614'));
  const bMag=$('#amBtnMag'); if(bMag) bMag.onclick=()=>_jump('[data-bm]', I18N.t('ui.text.10615'));
  const bDart=$('#amBtnDart'); if(bDart) bDart.onclick=()=>_jump('#dartCard', I18N.t('ui.text.10616'));
  const dirty=$('#amDirty');
  if(dirty){
    const n=(typeof appliedChanges==='number')?appliedChanges:0;
    dirty.textContent = n>0 ? I18N.t('ui.text.10624',{t1:n}) : I18N.t('ui.text.10625');
    dirty.superTitle='未装机';
  }
  /* ① 前置部件提示（不硬拦，只黄牌）：按本车已装设备，把缺的制导前置设备提示出来 */
  const _needsAll=[];
  (d.weapons||[]).forEach(w=>{ _gdNeeds(w.guidance||[]).forEach(k=>{ if(_needsAll.indexOf(k)<0) _needsAll.push(k); }); });
  if(_needsAll.length && curUnit){
    const cn={laser_range_finder:I18N.t('ui.text.10626'),radar:I18N.t('ui.text.10627'),thermal:I18N.t('ui.text.10628')};
    api('/api/devices/'+encodeURIComponent(curUnit)).then(r=>{
      const eq={}; ((r&&r.groups)||[]).forEach(g=>(g.items||[]).forEach(it=>{ if(it.equipped) eq[it.key]=true; }));
      const miss=_needsAll.filter(k=>!eq[k]).map(k=>cn[k]||k);
      if(miss.length) toast(I18N.t('ui.text.10613',{t1:miss.join(' / ')}),14000,true);
    }).catch(()=>{});
  }
}

export function dartLimits(d){
  const x=(d&&d.dartLimits)||{};
  return Object.assign({},DART_LIMITS_DEF,x,
    {materialDensity:Object.assign({},DART_LIMITS_DEF.materialDensity,x.materialDensity||{})});
}

export function loPenetration(L,D,rho,v){
  L=Number(L);D=Number(D);rho=Number(rho);v=Number(v);
  if(!(L>0)||!(D>0)||!(rho>0)||!(v>0)) return null;
  const fc=1/Math.tanh(0.283+0.0656*(L/D));
  return DART_C*L*fc*Math.sqrt(rho/7850)*Math.exp(-DART_K/(rho*v*v));
}

export function dartMaterialCn(m){const x=DART_MATERIALS.find(y=>y.v===m);return x?x.cn:(m||'—')}

export /* 一辆车的钢针弹清单（来自 /api/ammo 的 darts 字段；没有钢针返回空数组 → 区块不显示）。
 * **游戏里真正在用的弹（active）排前面**：同一门炮常有多条同名钢针弹链，
 * 只有 wpcost 登记过的那条会进游戏弹药列表；排前面+标注能避免玩家改错（改了不生效）。 */
function collectDarts(d){
  const arr=(d&&Array.isArray(d.darts))?d.darts.slice():[];
  return arr.sort((a,b)=>(b.active?1:0)-(a.active?1:0));
}

export function dartBlockHtml(d){
  const darts=collectDarts(d);
  if(!darts.length) return '';
  const lim=dartLimits(d);
  const dead=darts.filter(x=>!x.active).length;
  const nameCnt={};
  darts.forEach(x=>{const k=x.bulletName||'?';nameCnt[k]=(nameCnt[k]||0)+1});
  const rows=darts.map((x,di)=>{
    const nm=wname(x.bulletName,x.bulletType);
    const mat=x.material||'';
    const L=x.workingLength, rho=x.density, v=x.speed, D=x.D;
    const p=x.penetration;
    const isDead=!x.active;
    const dup=(nameCnt[x.bulletName||'?']||0)>1;
    const matOpts=DART_MATERIALS.map(m=>
      `<option value="${m.v}" ${m.v===mat?'selected':''}>${m.cn}（${m.rho} kg/m³）</option>`).join('');
    const missing=x.material&&!DART_MATERIALS.some(m=>m.v===mat)
      ?`<option value="${esc(mat)}" selected>${esc(mat)}（库外）</option>`:'';
    const altActive=darts.filter(y=>y!==x && y.active && (y.bulletName||'')===(x.bulletName||''))
      .map(y=>y.belt);
    const activeTag=isDead
      ?`<span class="tag bad" title="这条弹链没有登记进本车 wpcost 弹药表：游戏里根本不会出现这发弹，写回也不会生效">未登记 · 游戏内不生效</span>`
      :`<span class="tag ok" title="本车 wpcost 已登记（或默认弹链），游戏里真的会用这发弹">已登记 · 游戏内生效</span>`;
    const dupTag=dup
      ?`<span class="tag q" title="同一门炮里还有一条同名钢针（bulletName 相同），改之前先确认弹链名">同名×${nameCnt[x.bulletName||'?']}</span>`:'';
    const unsafe=(Array.isArray(x.unsafe)?x.unsafe:[]);
    const unsafeTag=unsafe.length
      ?`<span class="tag bad" title="当前已装进游戏的数值超出安全范围（${unsafe.join('、')}）：极端值可能导致开炮闪退，建议改回安全范围后写回">⚠ 当前值超界 ${unsafe.map(esc).join('、')}</span>`:'';
    const writeBtn=isDead
      ?`<button class="sm" disabled title="这条弹链没登记进本车弹药表，游戏里不会用这发弹；改了不生效。请改已登记的那条，或先到「弹药」页把它加入本车">写回游戏</button>`
      :`<button class="sm primary" data-dart-write title="把 L / 杆径 D / 密度 / 材质 / 初速 写进 bullet blk（先写内存，点右上「保存并安装到游戏」才真正进游戏）">写回游戏</button>`;
    return `<div class="belt dart" data-dk="${di}" data-blk="${esc(x.blk||'')}"
        data-belt="${esc(x.belt||'')}" data-ci="${esc(x.index)}" data-weight="${esc(x.weight||'bullet')}"
        data-active="${isDead?'0':'1'}" data-p0="${p==null?'':p}" data-orig-l="${num(L)}"
        data-orig-d="${num(D)}" data-orig-rho="${num(rho)}" data-orig-v="${num(v)}"
        data-orig-mat="${esc(mat)}">
      <div class="bh">
        <span class="id" title="${esc(x.bulletName||'')}">${esc(nm)}</span>
        <span class="tag" title="弹链名（炮文件里的 section 键）：同名钢针靠它区分">弹链 ${esc(x.belt||'—')}</span>
        <span class="tag" title="bulletType：钢针弹型">${esc(x.bulletType||'钢针')}</span>
        ${activeTag}${dupTag}${unsafeTag}
        <span class="sp"></span>
        <button class="sm" data-dart-reset title="把输入框恢复成游戏里当前的数值（不清除已写入内容）">恢复当前值</button>
        ${writeBtn}
      </div>
      <div class="bb">
        ${unsafe.length?`<div class="alert" id="dart_bad_${di}"><b>这发弹当前的 ${esc(unsafe.join('、'))} 超出安全范围</b>（可能是老版本工具写进去的）：
          极端数值会让游戏弹道/穿深计算异常、开炮闪退。建议把 L / D / 密度 / 初速都改回安全范围后写回。</div>`:''}
        ${isDead?`<div class="alert" id="dart_dead_${di}">这发弹的弹链 <code>${esc(x.belt)}</code> 没有登记进本车 wpcost 弹药表：
          <b>游戏里不会出现这发弹，写了也不生效</b>。
          ${altActive.length?`游戏里真正在用的同名钢针在弹链 <code>${altActive.map(esc).join('、')}</code>，请改那一发。`
            :`可以到「弹药」页把这发弹加入本车后再改。`}</div>`:''}
        <div class="seg-fields">
          <div><label title="工作杆长 lanzOdermattWorkingLength（mm）：LO 穿深的主旋钮，P 近似与 L 成正比。安全范围 ${lim.workingLength[0]}~${lim.workingLength[1]}">工作杆长 L（mm）<span class="hint">${lim.workingLength[0]}~${lim.workingLength[1]}</span></label>
            <input data-dart-l value="${num(L)}" data-orig="${num(L)}" placeholder="如 640"></div>
          <div><label title="杆径 damageCaliber（mm）：LO 公式里的 D，参与长径比 L/D（D 越小 L/D 越大）。写回时同步 ballisticCaliber。安全范围 ${lim.D[0]}~${lim.D[1]}">杆径 D（mm）<span class="hint">${lim.D[0]}~${lim.D[1]}</span></label>
            <input data-dart-d value="${num(D)}" data-orig="${num(D)}" placeholder="如 28"></div>
          <div><label title="材质 lanzOdermattMaterial：钨 tungsten / 贫铀 depletedUranium / 钢 steel。改材质会自动同步标准密度">材质</label>
            <select data-dart-mat data-orig="${esc(mat)}">${matOpts}${missing}</select></div>
          <div><label title="密度 lanzOdermattDensity（kg/m³）：P ∝ √ρp。只能取标准值 7760（钢）/17500（钨）/18600（贫铀）">密度 ρp（kg/m³）</label>
            <input data-dart-rho value="${num(rho)}" data-orig="${num(rho)}" placeholder="17500"></div>
          <div><label title="初速 bullet/speed（m/s）：影响 LO 速度项与弹道手感。安全范围 ${lim.speed[0]}~${lim.speed[1]}（太快会让弹道/物理算异常）">初速 v（m/s）<span class="hint">${lim.speed[0]}~${lim.speed[1]}</span></label>
            <input data-dart-v value="${num(v)}" data-orig="${num(v)}" placeholder="1980"></div>
        </div>
        <div class="eff-preview">
          <span title="游戏里当前数据按 LO 公式算出的穿深（0° 垂直 / RHA）">当前 P = <b>${p==null?'—':num(p)}</b> mm</span>
          <span title="按左边输入实时计算的预计穿深">预计 P = <b data-dart-p>${p==null?'—':num(p)}</b> mm</span>
          <span class="hint" id="dart_delta_${di}" data-dart-delta></span>
          <span class="hint" id="dart_ld_${di}" data-dart-ld>L/D = ${(D>0&&L>0)?num(L/D):'—'}</span>
        </div>
      </div></div>`;
  }).join('');
  return `<div class="card" id="dartCard">
    <h3>钢针修改器 <span class="sub">APFSDS · Lanz-Odermatt 穿深</span>
      <span class="tag ok">${darts.length} 发钢针</span>
      ${dead?`<span class="tag bad" title="这些弹链没有登记进本车弹药表，游戏里不会用；只在「已登记」的那发上写才生效">${dead} 发未登记</span>`:''}
      <span class="tag q" title="LO 公式没有质量项：mass / 火炮口径 caliber 不参与；杆径 D（damageCaliber）参与 L/D，会改变穿深">D 参与 L/D · mass/口径不参与</span>
      <span class="sp"></span>
      <span class="hint" id="dart_angle_note" title="穿深以 0° 垂直入射 / RHA 靶为准；游戏内 stat card 的 10m 穿深与模型误差 <1%">0° 垂直 · 10m</span>
    </h3>
    <div class="alert info">钢针用 <b>Lanz-Odermatt</b> 公式（<code>lanzOdermatt*</code> 字段），普通 AP 用德马尔（<code>demarre*</code>），
      两套系数<b>互斥</b>。校准公式：<code>P = 0.99·L·[1/tanh(0.283+0.0656·L/D)]·√(ρp/7850)·e^(−2.47e10/(ρp·v²))</code>，
      已用 292 / DM53 / 3BM60 / M774 / M829A2 实弹对照校准（误差 &lt;1%）。输入改一下，右边「预计 P」立刻更新。
      写回前请确认这发弹是「已登记 · 游戏内生效」的那条（同一门炮常有多条同名钢针，只有 wpcost 登记过的会进游戏）。
      安全范围：L ${lim.workingLength[0]}~${lim.workingLength[1]}mm · D ${lim.D[0]}~${lim.D[1]}mm · L/D ${lim.ld[0]}~${lim.ld[1]} · v ${lim.speed[0]}~${lim.speed[1]}m/s，超界直接拒绝（防开炮闪退）。</div>
    <div class="alert" title="LO 公式没有质量项：mass/Cx 只影响外弹道存速，caliber 是火炮口径，与穿深无关；但 damageCaliber（杆径 D）参与 L/D">
      <b>注意：改弹重 mass、火炮口径 caliber 不会改变钢针穿深</b>（LO 公式无质量项）；
      <b>杆径 D（damageCaliber）会</b> —— 它就是 L/D 里的 D，已加入上方输入框。
      本区块只写 <code>lanzOdermattWorkingLength / Density / Material</code> + <code>bullet/speed</code> +
      <code>bullet/damageCaliber &amp; ballisticCaliber</code>，不碰德马尔系数（两套系数互斥，混写会让引擎走错分支）。</div>
    ${rows}
  </div>`;
}

export /* 绑定钢针区块的输入/按钮（在 bindAmmo() 里调用） */
function bindDarts(){
  const lim=dartLimits(M||{});
  $$('#tabbox .dart').forEach(row=>{
    const L=row.querySelector('[data-dart-l]'), DIn=row.querySelector('[data-dart-d]');
    const R=row.querySelector('[data-dart-rho]'), V=row.querySelector('[data-dart-v]');
    const S=row.querySelector('[data-dart-mat]');
    const out=row.querySelector('[data-dart-p]'), dlt=row.querySelector('[data-dart-delta]');
    const ldEl=row.querySelector('[data-dart-ld]');
    if(!L||!DIn||!R||!V||!S||!out||!ldEl) return;
    const p0=parseFloat(row.dataset.p0);
    const numOrNaN=v=>{const f=parseFloat(v);return isFinite(f)?f:NaN};
    const upd=()=>{
      const Lv=numOrNaN(L.value), Dv=numOrNaN(DIn.value), rv=numOrNaN(R.value), vv=numOrNaN(V.value);
      const p=loPenetration(Lv,Dv,rv,vv);
      ldEl.textContent='L/D = '+((Dv>0&&Lv>0)?num(Lv/Dv):'—');
      if(p==null){ out.textContent='—'; dlt.textContent='参数无效'; dlt.className='hint'; return }
      out.textContent=p.toFixed(1);
      if(isFinite(p0)&&p0>0){
        const dd=p-p0;
        if(Math.abs(dd)<0.05) dlt.textContent='（未改动）';
        else dlt.textContent=`${dd>=0?'+':''}${dd.toFixed(1)} mm（${dd>=0?'+':''}${(dd/p0*100).toFixed(1)}%）`;
      }else dlt.textContent='';
      dlt.className='hint';
    };
    const syncChanged=()=>[L,DIn,R,V].forEach(i=>i&&i.classList.toggle('changed',i.value!==i.dataset.orig));
    [L,DIn,R,V].forEach(inp=>{
      inp.addEventListener('input',()=>{syncChanged();upd()});
      inp.addEventListener('change',()=>{syncChanged();upd()});
    });
    S.addEventListener('change',()=>{
      const rho=lim.materialDensity[S.value];
      if(rho) R.value=num(rho);          // 材质切换 → 自动带标准密度（必须自洽）
      syncChanged(); upd();
    });
    const rb=row.querySelector('[data-dart-reset]');
    if(rb) rb.onclick=()=>{
      L.value=row.dataset.origL; DIn.value=row.dataset.origD;
      R.value=row.dataset.origRho; V.value=row.dataset.origV;
      if(row.dataset.origMat) S.value=row.dataset.origMat;
      syncChanged(); upd();
    };
    const wb=row.querySelector('[data-dart-write]');
    if(wb) wb.onclick=async()=>{
      const unit=(M&&M.unit)||curUnit;
      if(!unit){ toast('先打开一个载具'); return }
      if(row.dataset.active!=='1'){
        toast('这发弹的弹链没登记进本车弹药表，游戏里不会用这发弹（写了不生效）；请改「已登记 · 游戏内生效」的那条',9000,true);
        return;
      }
      const Lv=numOrNaN(L.value), Dv=numOrNaN(DIn.value), rv=numOrNaN(R.value), vv=numOrNaN(V.value);
      if(![Lv,Dv,rv,vv].every(x=>isFinite(x)&&x>0)){ toast('L / 杆径 D / 密度 / 初速 都要填正数',6000,true); return }
      if(Lv<lim.workingLength[0]||Lv>lim.workingLength[1]){
        toast(`工作杆长应在 ${lim.workingLength[0]}~${lim.workingLength[1]} mm（库内实测 100~685；改太大游戏会异常）`,9000,true); return }
      if(Dv<lim.D[0]||Dv>lim.D[1]){
        toast(`杆径应在 ${lim.D[0]}~${lim.D[1]} mm（库内实测 9~44）`,8000,true); return }
      if(vv<lim.speed[0]||vv>lim.speed[1]){
        toast(`初速应在 ${lim.speed[0]}~${lim.speed[1]} m/s（太快会让弹道/物理算异常甚至闪退）`,9000,true); return }
      const stdDens=lim.density||[];
      const origRho=parseFloat(row.dataset.origRho);
      const rhoOk=stdDens.some(x=>Math.abs(rv-x)<1e-6) || (isFinite(origRho)&&Math.abs(rv-origRho)<1e-6);
      if(!rhoOk){ toast('密度只能取标准值 7760（钢）/ 17500（钨）/ 18600（贫铀）',8000,true); return }
      const ld=Lv/Dv;
      if(ld<lim.ld[0]||ld>lim.ld[1]){
        toast(`长径比 L/D = ${ld.toFixed(1)} 超出 ${lim.ld[0]}~${lim.ld[1]}（库内实测约 9~30）`,9000,true); return }
      await flushAmmoEdits().catch(()=>0);   // 先把本页其它已改输入写进内存，避免重渲染丢失
      const ch={kind:'dart_pen',unit,blk:row.dataset.blk,belt:row.dataset.belt,
        index:+row.dataset.ci||0,weight:row.dataset.weight||'bullet',
        workingLength:Lv,damageCaliber:Dv,density:rv,material:S.value,speed:vv};
      const j=await post('/api/save',{changes:[ch]});
      const r=(j.results||[])[0]||{};
      if(j.ok&&r.ok){
        if(r.nochange){ toast('数值和当前完全一样，没有需要写回的变化',6000); return }
        const nd=r.dart||{};
        appliedChanges++; updateDirtyBadge();
        const nm=(row.querySelector('.id')||{}).textContent||'钢针';
        toast(`已写入内存：${esc(nm)} `+
          `L=${num(nd.workingLength)}mm · D=${num(nd.D)}mm · ${esc(dartMaterialCn(nd.material))} ${num(nd.density)}kg/m³ · `+
          `${num(nd.speed)}m/s → 预计穿深 <b>${nd.penetration==null?'—':num(nd.penetration)}</b> mm`+
          `<br><span class="hint">还没进游戏：点右上「保存并安装到游戏」才写盘</span>`,10000);
        await reloadAmmo();        // 重拉服务端最新值（读回确认）
      }else{
        toast('写回失败：'+esc(r.error||j.error||'未知错误'),10000,true);
      }
    };
    upd();
  });
}

export function guidanceNeedTags(w){
  const needs=_gdNeeds(w.guidance||[]);
  if(!needs.length) return '';
  const cn={laser_range_finder:'激光照射器',radar:'雷达',thermal:'红外/热成像'};
  return needs.map(k=>`<span class="tag warn" data-needdev="${esc(k)}" title="${esc(I18N.t('ui.text.10611'))}">${esc(I18N.t('ui.text.10612',{t1:cn[k]||k}))}</span>`).join('');
}

export function ammoWeaponCards(d){
  /* 地面载具（坦克/舰船/人）的「携弹量」在**载具 blk** 的 commonWeapons/Weapon/bullets 里；
     飞机/直升机的每门备弹由 weapon.bullets + 载具 blk 镜像双写（data-wm 通道，别动）。 */
  const ground=d.kind!=='air'&&d.kind!=='helicopter';
  return d.weapons.map((w,wi)=>{
    if(!w.exists&&!w.mounts.filter(m=>m.blk).length) return '';
    const isRocket=w.category==='rocket'||(w.category||'').startsWith('missile');
    const isBomb=w.category==='bomb';
    const isTorpedo=w.category==='torpedo';
    const hasOwnBody=(isRocket&&w.rocket)||(isBomb&&w.bomb);
    const body=(isTorpedo&&w.torpedo)
      ?torpedoReadonlyHtml(w)
      :hasOwnBody
        ?(isRocket?missileEditorHtml(w):bombEditorHtml(w))
        :(w.belts.map((b,bi)=>beltHtml(w,b)).join('')||((w.category==='container'||w.category==='countermeasure_pod'||w.category==='gunpod')
            ?'<div class="hint" style="padding:var(--sp-3)">这是<b>挂架/容器</b>（如地狱火/AIM-9 挂架）：容器本身没有 <code>guidance</code> 块；<b>导引头/制导方式/导弹参数请到「弹药库」里改它引用的内层导弹文件</b>（如 <code>us_hellfire_agm_114_k</code>）；容器只负责挂载数量/阻力/图标。'
            :'<div class="hint" style="padding:var(--sp-3)">这门炮没有可编辑的弹链</div>'));
    const catTag=w.categoryCn?`<span class="tag${(w.category||'').startsWith('missile')?' mis':''}">${esc(w.categoryCn)}</span>`:'';
    const torpTag=(isTorpedo&&w.torpedo&&w.torpedo.explosiveMass!=null)
      ?`<span class="tag mis" title="鱼雷当量 explosiveMass">当量 ${num(w.torpedo.explosiveMass)}</span>`:'';
    const presetTag=((w.mounts||[]).some(m=>m.preset))
      ?`<span class="tag" title="${esc([...new Set((w.mounts||[]).map(m=>m.preset).filter(Boolean))].join(' / '))}">来自 weapon_presets 预设</span>`:'';
    const wcn=wname(w.path||w.blk,w.categoryCn||'武器');
    return `<div class="card"><h3>武器 ${wi+1} · ${esc(wcn)}
      <span class="sub" title="${esc(w.path||w.blk||'（空 blk）')}">（悬停看文件路径）</span>
      ${catTag}${torpTag}${presetTag}
      <span class="tag">挂点×${w.mounts.length}</span>
      ${(()=>{ const b=w.stats.bullets;
        if(b==null||b==='') return '';
        const neg = Number(b) < 0;   // 地面炮 -1 = 占位符，炮文件不计数
        return neg
          ? `<span class="tag warn" title="${esc(I18N.t('ui.text.10941'))}">携弹 ${num(b)} · ${esc(I18N.t('ui.text.10942'))}</span>`
          : `<span class="tag" title="weapon.bullets：这门炮的携弹量">携弹 ${num(b)}</span>`; })()}
      ${(()=>{ /* 生效携弹量：套用已启用改装件 effects 覆写后的真值（虎王 smoke 覆写=70） */
        const eff=w.effectiveBullets;
        if(eff==null) return '';
        const base=w.vehicleBullets;
        const over=(eff!==base)||!!w.effectiveOverriddenBy;
        return over
          ? `<span class="tag bad" title="${esc(I18N.t('ui.text.10950'))}">${esc(I18N.t('ui.text.10948'))} ${num(eff)} · ${esc(I18N.t('ui.text.10949',{t1:(w.effectiveOverriddenBy||'?')}))}</span>`
          : `<span class="tag" title="${esc(I18N.t('ui.text.10950'))}">${esc(I18N.t('ui.text.10948'))} ${num(eff)}</span>`; })()}
      ${(w.bulletOverrides&&w.bulletOverrides.length)? w.bulletOverrides.map(o=>
          `<span class="tag ${o.enabled?'warn':''}" title="${esc(I18N.t('ui.text.10950'))}">${esc(o.mod)}: ${num(o.bullets)}${o.enabled?'':'（未启用）'}</span>`).join('') : ''}
      ${w.stats.shotFreq?`<span class="tag" title="射速（shotFreq，发/秒）：装填间隔 = 1 / shotFreq">${shotFreqShort(w.stats.shotFreq)}</span>`:''}
      ${w.stats.isBulletBelt?'<span class="tag" title="isBulletBelt：这条弹链按弹链装填">弹链装填</span>':''}
      ${(w.stats.maxDeltaAngle!=null||w.stats.maxDeltaAngleVertical!=null)?`<span class="tag" title="${esc(I18N.t('ui.text.10670'))}">${esc(I18N.t('ui.text.10671',{t1:w.stats.maxDeltaAngle!=null?num(w.stats.maxDeltaAngle):'—'}))}</span>`:''}
      <button class="sm" onclick="newBeltDialog('${esc(w.path||'')}','${esc(w.name||'')}')" title="按选定弹种与数量新建一条弹链（会复制源弹链结构）">新建弹链</button>
      <button class="sm ghost" data-revert-weapon="${esc(w.path||'')}" title="丢弃该武器文件（含 _default 副本）本会话的全部 in-memory 编辑，回到归档原值。注意：只还原炮文件里的 weapon.bullets / 弹参数；wpcost 的「备弹 ammoCount」改动用每条弹链旁的「还原备弹」按钮">还原此武器原值</button>
      ${w.error?`<span class="tag bad">${esc(w.error)}</span>`:''}</h3>
      ${(w.stats.maxDeltaAngle!=null||w.stats.maxDeltaAngleVertical!=null)?`<div class="kv" style="margin:var(--sp-2) 0">
        <div><label title="${esc(I18N.t('ui.text.10670'))}">${esc(I18N.t('ui.text.10672'))}</label>
          <input data-gd="h" data-blk="${esc(w.path||w.blk||'')}" value="${num(w.stats.maxDeltaAngle)}" data-orig="${num(w.stats.maxDeltaAngle)}"
            title="${esc(I18N.t('ui.text.10673'))}"></div>
        ${w.stats.maxDeltaAngleVertical!=null?`<div><label title="${esc(I18N.t('ui.text.10674'))}">${esc(I18N.t('ui.text.10675'))}</label>
          <input data-gd="v" data-blk="${esc(w.path||w.blk||'')}" value="${num(w.stats.maxDeltaAngleVertical)}" data-orig="${num(w.stats.maxDeltaAngleVertical)}"
            title="${esc(I18N.t('ui.text.10674'))}"></div>`:''}
        <div style="grid-column:1/-1"><span class="hint">${esc(I18N.t('ui.text.10676'))}</span></div>
      </div>`:''}
      ${hasOwnBody?'':(ground?(w.vehicleBullets==null?'':`<div class="kv" style="margin:var(--sp-2) 0">
        <div><label title="${esc(I18N.t('ui.text.10968'))}">${esc(I18N.t('ui.text.10963'))} ★</label>
          <input data-vb="bullets" data-blk="${esc(w.blk||'')}" value="${num(w.vehicleBullets)}" data-orig="${num(w.vehicleBullets)}"
            placeholder="commonWeapons/Weapon/bullets"
            title="${esc(I18N.t('ui.text.10968'))}"></div>
        <div style="align-self:end"><button class="sm" type="button" onclick="openAmmoDistributeDialog()" title="按门设携弹量，或填该炮总弹量后均分">总备弹分配</button>
          <label class="hint" style="display:block;margin-top:var(--sp-2)" title="${esc(I18N.t('ui.text.10950'))}"><input type="checkbox" data-vb-drop="${esc(w.blk||'')}"> ${esc(I18N.t('ui.text.10951'))}</label></div>
        <div style="grid-column:1/-1"><span class="hint">这一项<b>就是游戏里能带多少发</b>：载具 blk 的 <code>commonWeapons/Weapon/bullets</code>（多门炮各改各的）。炮文件里的 <code>weapon.bullets</code> 对地面炮是 <code>-1</code> 占位、不参与计数；下面每条弹链的「备弹 ammoCount/maxCount」是<b>改装/补给经济口径</b>（每次购买发数 / 补给库上限），改它不会改游戏内携弹量。</span></div>
      </div>`):`<div class="kv" style="margin:var(--sp-2) 0">
        <div><label title="${esc(I18N.t('ui.text.10968'))}">${esc(I18N.t('ui.text.10963'))}（每门）</label>
          <input data-wm="bullets" data-blk="${esc(w.path||'')}" value="${num(w.stats.bullets)}" data-orig="${num(w.stats.bullets)}" placeholder="weapon.bullets" title="weapon.bullets：整门炮的总携弹量。改大 = 带更多；改小 = 更少"></div>
        <div><label title="${esc(I18N.t('ui.text.10967'))}">${esc(I18N.t('ui.text.10959'))}</label>
          <input data-wm="bulletsCartridge" data-blk="${esc(w.path||'')}" value="${num(w.stats.bulletsCartridge)}" data-orig="${num(w.stats.bulletsCartridge)}" placeholder="weapon.bulletsCartridge" title="weapon.bulletsCartridge：整门炮一次能压几个弹夹（弹巢容量）。一般不用改"></div>
        <div style="align-self:end"><button class="sm" type="button" onclick="openAmmoDistributeDialog()" title="按门设携弹量，或填总备弹量后均分">总备弹分配</button></div>
        <div style="grid-column:1/-1"><span class="hint">这两项是<b>整门炮共用</b>的武器参数。飞机真正生效的每门备弹是载具 blk 的 <code>commonWeapons/Weapon/bullets</code>（本工具会同步写两处）；弹链旁的「备弹 ammoCount」是改装/补给口径。</span></div>
      </div>`)}
      ${hasOwnBody?'':`<div class="kv" style="margin:var(--sp-2) 0">
        <div><label title="射速（shotFreq，发/秒）：装填间隔 = 1 / shotFreq">${w.stats.shotFreq>0&&w.stats.shotFreq<1?I18N.t('ui.text.9980',{t1:Math.round(1/w.stats.shotFreq)}):I18N.t('ui.text.678')}</label>
          <input data-rl="shotFreq" data-blk="${esc(w.path||'')}" value="${num(w.stats.shotFreq)}" data-orig="${num(w.stats.shotFreq)}" placeholder="shotFreq" title="射速：每秒发射数。88mm KwK43 shotFreq=0.117 ≈ 8.5 秒/发；机枪 shotFreq=100 ≈ 100 发/秒">
          ${(()=>{ const eff=w.effectiveShotFreq, ov=w.shotFreqOverrides||[];
            if(eff==null) return '';
            if(!ov.length) return `<span class="tag" title="${esc(I18N.t('ui.text.10950'))}">${esc(I18N.t('ui.text.10952'))} ${num(eff)}</span>`;
            return `<span class="tag bad" title="${esc(I18N.t('ui.text.10950'))}">${esc(I18N.t('ui.text.10952'))} ${num(eff)} · ${esc(I18N.t('ui.text.10953',{t1:ov.map(o=>o.mod).join('/')}))}</span>`; })()}</div>
        ${w.stats.reloadTime!=null?`<div><label title="reloadTime：换弹/装填时间（秒）">换弹时间（秒）</label>
          <input data-rl="reloadTime" data-blk="${esc(w.path||'')}" value="${num(w.stats.reloadTime)}" data-orig="${num(w.stats.reloadTime)}" placeholder="reloadTime" title="换弹时间（机枪弹链换弹等），单位秒"></div>`:''}
        <div style="grid-column:1/-1"><span class="hint">${w.stats.shotFreq>0
          ? (w.stats.shotFreq>=1 ? I18N.t('ui.text.9982',{t1:Math.round(w.stats.shotFreq*60),t2:num(w.stats.shotFreq)}) : I18N.t('ui.text.9983',{t1:(1/w.stats.shotFreq).toFixed(1)}))
          : ''}${w.stats.shotFreq>0?' · ':''}整门炮共用</span></div>
      </div>`}
      ${w.category==='container'?`<div class="hint" style="margin:var(--sp-4) 0 0">这是<b>挂架 / 火箭巢容器</b>：这里改的是「每巢发数、吊舱阻力」这类<b>容器</b>属性。火箭弹本体（质量 / 推力 / 装药 / 阻力）在<b>「弹药」页</b>对应的火箭条目里改；改弹体时会连字节相同的 <code>_default</code> 副本一起写，游戏里才一定生效。</div>`:''}
      ${body}</div>`;
  }).join('');
}

export function beltHtml(w,b){
  const shared=ammoBeltShared(w,b);
  const added=!!b.addedByTool;         // 由「加入此炮弹」登记进本车（可移除）
  /* 地面车（坦克/舰船）：wpcost 的 ammoCount/maxCount 只是**改装/补给经济口径**
     （游戏 backend/modifications.py：ammoCount=每次购买发数、maxCount=补给库存上限），
     改它并不改游戏里能带多少发 —— 携弹量在武器卡片的「总弹量」（commonWeapons/Weapon/bullets）。 */
  const ground=!!(M&&M.kind!=='air'&&M.kind!=='helicopter');
  const amTip=ground
    ?'wpcost 的 ammoCount/maxCount 是改装/补给经济口径（每次购买发数 / 补给库存上限），改它不会改游戏内携弹量；要改携弹请用上面武器卡片的「总弹量」'
    :'wpcost 里登记的 ammoCount（每次购买/补给发数）与 maxCount（补给库存上限）。飞机真正生效的每门备弹是载具 blk 的 commonWeapons/Weapon/bullets（本工具双写）';
  const reg=b.registered?`<span class="tag ok">已注册 wpcost</span>`:`<span class="tag">未注册</span>`;
  const mod=b.mod?`<span class="tag">ammoCount ${num(b.mod.ammoCount)} · maxCount ${num(b.mod.maxCount)}</span>`:'';
  const mag=`
    <div class="mag"><span title="${esc(I18N.t('ui.text.10966'))}">${esc(I18N.t('ui.text.10958'))}</span>
      <input data-bm="bulletCount" data-unit="${esc(curUnit||'')}" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}"
        value="${b.bullets.every(x=>x.bulletCount!==null)?num(b.bullets[0].bulletCount):''}"
        data-orig="${b.bullets.every(x=>x.bulletCount!==null)?num(b.bullets[0].bulletCount):''}"
        placeholder="单发数" title="单发装填数（bulletCount）：每个弹位装几发。改大 = 每发位置装更多弹药"> ×${b.bullets.length} 种 = <b>${b.bulletCountSum||'—'}</b> 发
      <span title="${esc(I18N.t('ui.text.10967'))}">${esc(I18N.t('ui.text.10959'))}</span>
      <input data-bm="bulletsCartridge" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}"
        value="${num(b.bulletsCartridge)}" data-orig="${num(b.bulletsCartridge)}" placeholder="${esc(I18N.t('ui.text.10959'))}" title="${esc(I18N.t('ui.text.10967'))}">
      ${b.registered?`<span title="${esc(I18N.t('ui.text.10969'))}">${esc(I18N.t('ui.text.10961'))}</span>
      <input data-am="ammoCount" data-mod="${esc(b.modKey)}" data-belt="${esc(b.id)}" data-link="supply|${esc(b.modKey)}|ammoCount" value="${num(b.mod.ammoCount)}"
        data-orig="${num(b.mod.ammoCount)}" placeholder="${esc(I18N.t('ui.text.10972'))}" title="${esc(I18N.t('ui.text.10969'))}">
      <input data-am="maxCount" data-mod="${esc(b.modKey)}" data-belt="${esc(b.id)}" value="${num(b.mod.maxCount)}"
        data-orig="${num(b.mod.maxCount)}" placeholder="${esc(I18N.t('ui.text.10962'))}" title="${esc(I18N.t('ui.text.10970'))}">
      <button type="button" class="sm" data-revert-ammo="1" data-mod="${esc(b.modKey)}" title="把该弹种的 ammoCount/maxCount 还原为原版（client 归档原值），只动这两个数，不动别的弹种">还原${ground?'补给':'备弹'}</button>`:''}
      <span class="hint" title="${esc(I18N.t('ui.text.10960'))}">${esc(I18N.t('ui.text.10960'))}</span></div>`;

  const rows=b.bullets.map(bl=>{
    const sh=bl.shatter;
    const tag=bl.bulletType?`<span class="tag">${esc(bl.bulletType)}</span>`:'';
    return `<tr>
      <td>#${bl.i} ${tag}</td>
        <td class="pname" title="${esc(bl.bulletName||'')}">${esc(wname(bl.bulletName,bl.bulletType)||((bl.bulletType&&('('+bl.bulletType+')'))||('弹种 #'+bl.i)))}</td>
      <td><input data-bf="mass" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}"
            value="${num(bl.mass)}" data-orig="${num(bl.mass)}"></td>
      <td><input data-bf="explosiveMass" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}"
            value="${num(bl.explosiveMass)}" data-orig="${num(bl.explosiveMass)}"></td>
      <td>${sh?`<input style="width:70px;border-color:var(--color-status-warning-bg)" data-bf="countPortion" data-blk="${esc(w.path||'')}"
            data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(sh.countPortion)}" data-orig="${num(sh.countPortion)}">`
          :'<span class="hint">无 shatter</span>'}</td>
      <td>${sh?`<input data-bf="useRealShatters" data-bool="1" data-blk="${esc(w.path||'')}"
            data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${sh.useRealShatters?'1':'0'}" data-orig="${sh.useRealShatters?'1':'0'}">`:'—'}</td>
      <td>${sh?sh.segments.length+' 段':'—'}</td>
      <td>${bl.bulletCount!==null?`<input data-bf="bulletCount" data-int="1" data-blk="${esc(w.path||'')}"
            data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(bl.bulletCount)}" data-orig="${num(bl.bulletCount)}">`:'—'}</td>
      <td><button class="sm" data-exp="${esc(w.path||'')}|${esc(b.id)}|${bl.i}">展开</button>
        <label class="mini" title="${esc(I18N.t('ui.text.10785'))}"><input type="checkbox" data-bullet-force> ${esc(I18N.t('ui.text.10785'))}</label>
        <button class="sm" data-bullet-fix="${esc(w.path||'')}|${esc(b.id)}|${esc(bl.bulletName||'')}" title="修复这发弹在游戏里的显示（补 wpcost/catalog/lang/孪生镜像）">${esc(I18N.t('ui.text.10786'))}</button>
        <button class="sm danger" data-bullet-del="${esc(w.path||'')}|${esc(b.id)}|${esc(bl.bulletName||'')}" title="从这条弹链删除这发子弹药（bullet_remove）">删</button></td></tr>
      <tr class="hide" data-exp-row="${esc(w.path||'')}|${esc(b.id)}|${bl.i}"><td colspan="9">${
        bulletEditorHtml(w,b,bl)}</td></tr>`;
  }).join('');

  return `<div class="belt"${shared?' data-shared="1"':''}>
    <div class="bh"><span class="id" title="原始弹链名：${esc(b.id)}">${esc(beltNameCn(b.id))}</span>
      <span class="tag" title="默认弹链 = 顶层 bullet 列表；section = 炮文件里的具名弹种节">${b.kind==='default'?'默认弹链':'弹种节'}</span>
      <span class="tag">${b.bullets.length} 种弹</span>${reg}${mod}
      ${shared?`<span class="tag bad" title="这条弹链只在共享炮文件里；本车 wpcost 的 modifications 没有它 → 游戏内用不到">本车没有</span>`:''}
      ${added?`<span class="tag ok" title="由「加入此炮弹」登记进本车（只改了本车 wpcost，没动共享炮文件）">工具加入</span>`:''}
      <span class="sp"></span>
      ${shared&&b.canAdd?`<button type="button" class="sm" data-ammo-unlock="${esc(w.path||'')}|${esc(b.id)}"
        title="把这发弹登记进本车（免费、无前置；只写本车 wpcost + 本车 blk 占位，不改共享炮文件）。保存并安装后，进游戏改装界面可能需要免费购买/装配一次">＋ 加入此炮弹</button>`:''}
      ${shared&&!b.canAdd?`<span class="tag bad" title="这个弹种只存在于炮文件、游戏的改装体系（config/modifications.blk）里没有定义，无法加入">无法加入</span>`:''}
      ${added?`<button type="button" class="sm danger" data-ammo-lock="${esc(w.path||'')}|${esc(b.id)}"
        title="从本车移除这条弹种（只删本工具加的 wpcost 条目与占位块，不动共享炮文件）">移除此炮弹</button>`:''}
      <button class="sm" data-mult="${esc(w.path||'')}|${esc(b.id)}">整条弹链（所有弹位） ×N</button>
      ${b.kind==='section'&&/(^|_)_user\d*$/i.test(b.id)?`<button class="sm danger" data-belt-del="${esc(w.path||'')}|${esc(b.id)}"
        title="删除这条弹链（belt_remove）：只删工具建的 *_user section。炮文件多车共用，删了同炮的车都会少这条">删弹链</button>`:''}
    </div>
    <div class="bb">${shared&&b.canAdd?`<div class="hint" style="margin:var(--sp-1) 0 5px">「加入此炮弹」只把这发弹登记进本车（免费、无前置；<b>不改共享炮文件</b>，不影响别的车）。保存并安装后，<b>进游戏「改装」界面可能需要免费购买 / 装配一次</b>，弹种才会出现在弹药列表。</div>`:''}${added?`<div class="hint" style="margin:var(--sp-1) 0 5px">这是本工具加进来的弹种（只写在本车 wpcost）。游戏里若没看到，去改装界面免费购买 / 装配一次；不想保留点右上「移除此炮弹」。</div>`:''}${mag}
      <div style="max-height:420px;overflow:auto"><table>
        <thead><tr><th title="这一发在弹链里的序号（从上到下依次装填）">序号</th>
        <th title="弹种名（bulletName）：游戏里显示的中文全名">弹种名</th>
        <th title="弹丸质量（kg），影响德马尔穿深与弹道">弹重 kg</th>
        <th title="装药质量（kg）：高爆/破甲弹的主要毁伤来源">装药 kg</th>
        <th title="破片系数（countPortion）：破片数量系数，越大碎片越多">破片系数</th>
        <th title="真实破片开关（useRealShatters）：1=按破片段真实生成碎片，0=简化计算">真实破片</th>
        <th title="破片段数：shatter/segment 的重名节点数（通常 5 段或 3 段）">破片段数</th>
        <th title="单发装填数（bulletCount）：这条弹链里该弹种装几发">单发数</th><th></th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </div></div>`;
}

export function bulletEditorHtml(w,b,bl){
  const sh=bl.shatter, kin=bl.kinetic||{};
  const segs=sh?sh.segments.map((s,i)=>`<tr data-sg-row="${i}"><td>#${i}</td>
    <td><input data-sg="${i}|countPortion" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(s.countPortion)}" data-orig="${num(s.countPortion)}" title="这一段占总破片数的比例（countPortion）"></td>
    <td><input data-sg="${i}|penetrationScale" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(s.penetrationScale)}" data-orig="${num(s.penetrationScale)}" title="穿深系数（penetrationScale）：该段破片的穿甲能力比例"></td>
    <td><input data-sg="${i}|radiusScale" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(s.radiusScale)}" data-orig="${num(s.radiusScale)}" title="半径系数（radiusScale）：该段破片的扩散半径比例"></td>
    <td><input data-sg="${i}|damageScale" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(s.damageScale)}" data-orig="${num(s.damageScale)}" title="伤害系数（damageScale）：该段破片的伤害比例"></td>
    <td class="hint">${(s.angles||[]).join('° ~ ')}°</td></tr>`).join(''):'';
  const hp=(bl.hitpower||[]).map(([k,xy])=>`<tr><td class="pname">${esc(k)}</td>
    <td><input data-hp="${esc(k)}|0" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(xy?xy[0]:'')}" data-orig="${num(xy?xy[0]:'')}" title="穿深系数（hitpower 的 x）"></td>
    <td><input data-hp="${esc(k)}|1" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(xy?xy[1]:'')}" data-orig="${num(xy?xy[1]:'')}" title="距离（米，hitpower 的 y）"></td></tr>`).join('');
  const KIN_CN={demarrePenetrationK:'穿深系数 K',demarreSpeedPow:'速度指数',
    demarreMassPow:'质量指数',demarreCaliberPow:'口径指数'};
  const KIN_TIP={demarrePenetrationK:'德马尔公式的系数 K：整体缩放穿深',
    demarreSpeedPow:'弹速的指数（通常 ≈1.43）',demarreMassPow:'弹重的指数（通常 ≈0.5）',
    demarreCaliberPow:'口径的指数（通常 ≈0.5）'};
  const kinFields=['demarrePenetrationK','demarreSpeedPow','demarreMassPow','demarreCaliberPow']
    .map(f=>`<div><label title="${esc(KIN_TIP[f]||f)}">${esc(KIN_CN[f]||f)}</label><input data-kf="${f}" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(kin[f])}" data-orig="${num(kin[f])}" title="${esc(KIN_TIP[f]||f)}"></div>`).join('');
  const typeSel=`<div style="margin:var(--sp-4) 0 var(--sp-1);font-weight:600;color:var(--acc);display:flex;gap:var(--sp-4);align-items:center;flex-wrap:wrap">${esc(I18N.t('ui.text.11206'))} · 弹种 / 装药 / 弹道 <button type="button" class="sm ghost" data-glossary-open="firepower">${esc(I18N.t('ui.text.11177'))}</button></div>
    <div class="seg-fields">
      <div><label title="弹药类型 bulletType：决定弹道与毁伤模型。ap=穿甲 aphe=穿甲爆破 heat_tank=破甲 he_frag=杀伤爆破 apds_fs_tank=尾翼脱壳 aam=空空导弹（悬停看全部取值）">弹药类型</label>
        ${optSelect(`data-bf="bulletType" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" data-orig="${esc(bl.bulletType||'')}" title="bulletType：弹药类型（有限取值，用下拉）"`, bl.bulletType, BULLET_TYPES)}</div>
      <div><label title="装药类型 explosiveType：决定炸药能量密度（tnt=1.0 / rdx=1.6 / comp_b=1.31 …）。能量密度可在「装药能量密度」按钮里改">装药类型</label>
        ${optSelect(`data-bf="explosiveType" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" data-orig="${esc(bl.explosiveType||'')}" title="explosiveType：装药类型，影响等效 TNT 与爆炸威力"`, bl.explosiveType, EXPLOSIVE_TYPES)}</div>
      <div><label title="炮口初速（米/秒），对应字段 bullet/speed。弹速越高，穿深（德马尔）与弹道越平直">弹速 m/s</label>
        <input data-bf="speed" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(bl.speed)}" data-orig="${num(bl.speed)}" title="speed：炮口初速（m/s）"></div>
      <div><label title="后坐力系数 bullet/recoilMultiplier：HE/HEAT 常见 0.05，越小后坐越轻">后坐力系数</label>
        <input data-bf="recoilMultiplier" data-blk="${esc(w.path||'')}" data-belt="${esc(b.id)}" data-ci="${bl.i}" value="${num(bl.recoilMultiplier)}" data-orig="${num(bl.recoilMultiplier)}" title="recoilMultiplier：后坐力系数"></div>
    </div>`;
  return `<div class="seg" data-caliber="${num(bl.caliber)}">
    <div class="hint" title="伤害块路径：shatter/kinetic 在 blk 里的实际位置">伤害块位置：<code>${esc(sh?sh.path:kin.path||'—')}</code>
      ｜ 口径 ${num(bl.caliber)} m · 阻力 Cx ${num(bl.Cx)}</div>
    ${typeSel}
    ${effPreviewHtml(bl)}
    <details class="fold"><summary>${esc(I18N.t('ui.text.11207'))} · 破片 / 命中威力 / 德马尔穿深</summary>
    <div class="hint" style="margin:var(--sp-2) 0;color:var(--warn)">⚠ ${esc(I18N.t('ui.text.11209'))}</div>
    ${sh?`<div style="margin:var(--sp-3) 0 var(--sp-1);font-weight:600;color:var(--acc)">破片段（segment 是重名节点，改一个只影响一段）</div>
    <table><thead><tr><th title="破片段的序号">段</th>
      <th title="该段占总破片数的比例（countPortion）">数量系数</th>
      <th title="该段破片的穿甲能力比例（penetrationScale）">穿深系数</th>
      <th title="该段破片的扩散半径比例（radiusScale）">半径系数</th>
      <th title="该段破片的伤害比例（damageScale）">伤害系数</th><th>角度</th></tr></thead>
    <tbody>${segs}</tbody></table>`:`<div class="hint">这一发没有 shatter 块（AP/APDS 常见）。要加就得复制一个带 shatter 的真实弹种。</div>`}
    <div style="margin:var(--sp-5) 0 var(--sp-1);font-weight:600;color:var(--acc)" title="hitpower：按距离衰减的穿深系数（p2 = 系数, 距离 m）">命中威力（穿深系数 / 距离）</div>
    ${hp?`<table><tbody>${hp}</tbody></table>`:'<div class="hint">没有 hitpower 块</div>'}
    <div style="margin:var(--sp-5) 0 var(--sp-1);font-weight:600;color:var(--acc)" title="德马尔公式：P = K × m^质量指数 × v^速度指数 ÷ d^口径指数">德马尔公式系数（决定穿深）</div>
    <div class="kv">${kinFields||'<span class="hint">没有 kinetic 块</span>'}</div>
    </details>
  </div>`;
}

export /* 「加入此炮弹 / 移除此炮弹」：只改本车 wpcost（后端 ammo_unlock），不动共享炮文件。
   加/删后重拉弹药页：按钮状态、条数、「本车没有」分组都会跟着变。 */
async function ammoUnlockToggle(btn, spec, on){
  const belt=String(spec||'').split('|').pop();
  if(!belt){ toast('缺弹链名'); return; }
  btn.disabled=true;
  const j=await post('/api/save',{changes:[{kind:'ammo_unlock',unit:curUnit,belt,on:!!on}]});
  const r=(j.results||[])[0]||{};
  btn.disabled=false;
  if(j.ok&&r.ok){
    appliedChanges++; if(typeof updateDirtyBadge==='function') updateDirtyBadge();
    toast((on?'已加入「':'已移除「')+beltNameCn(belt)+'」'
      +(on?'：保存并安装后，进游戏改装界面可能需要免费购买 / 装配一次':''),10000);
    await reloadAmmo();
  }else{
    toast('失败：'+esc(r.error||j.error||'未知错误'),10000,true);
  }
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.ammoBeltUsable = ammoBeltUsable;
window.ammoGunHasModTree = ammoGunHasModTree;
window.ammoBeltShared = ammoBeltShared;
window.ammoBeltStats = ammoBeltStats;
window.stowageCardHtml = stowageCardHtml;
window.renderAmmo = renderAmmo;
window.dartLimits = dartLimits;
window.loPenetration = loPenetration;
window.dartMaterialCn = dartMaterialCn;
window.collectDarts = collectDarts;
window.dartBlockHtml = dartBlockHtml;
window.bindDarts = bindDarts;
window.guidanceNeedTags = guidanceNeedTags;
window.ammoWeaponCards = ammoWeaponCards;
window.beltHtml = beltHtml;
window.bulletEditorHtml = bulletEditorHtml;
window.ammoUnlockToggle = ammoUnlockToggle;
