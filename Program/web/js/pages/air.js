/* ============================================================================
 * WT 改模工具 · 飞机页（B4 逐页迁移，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用页面渲染函数，
 *   所以页面函数必须保持经典脚本语义：顶层 function 声明天然进 window，
 *   全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03（在已有 pages/* 之后）：
 *   <script src="/js/pages/air.js?v=3.9.1"></script>
 * 维护：本文件只做逐字符搬运，**不要在这里顺手重构**；改逻辑请另开提交。
 *      迁回/回滚：python B4-migrate.py restore air（team/work/wtmodtool/refactor2）。
 * ========================================================================== */

/* 以下函数自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ==================================================================== 飞机页 */
function airCn(n){
  const s=String(n||'').toLowerCase();
  if(s.includes('fuse')||s.includes('fuselage')) return '机身';
  if(s.includes('wing')) return '机翼';
  if(s.includes('aileron')) return '副翼';
  if(s.includes('elevator')) return '升降舵';
  if(s.includes('rudder')) return '方向舵';
  if(s.includes('stab')) return '水平安定面';
  if(s.includes('fin')) return '垂尾';
  if(s.includes('flap')) return '襟翼';
  if(s.includes('spar')) return '翼梁';
  if(s.includes('tail')) return '尾段';
  if(s.includes('cannon')||s.includes('mgun')) return '机炮';
  if(s.includes('engine')) return '发动机';
  if(s.includes('pilot')) return '飞行员';
  if(s.includes('tank')) return '油箱';
  if(s.includes('gear')) return '起落架';
  if(s.includes('oil')) return '滑油';
  if(s.includes('water')) return '冷却液';
  if(s.includes('cover')) return '盖板';
  if(s.includes('control')) return '操纵索';
  if(s.includes('armor')) return '装甲板';
  return '其他';
}

function airAeroRow(bucket,key){
  const a=AIR.aero[bucket]||{};
  if(a[key]===undefined) return '';
  const arr=Array.isArray(a[key]);
  const val=arr?a[key].join(', '):num(a[key]);
  const tip=AIR.docs?.[key]||'';
  const label=esc(AIR_LABEL[key]||key);
  if(arr){
    // 向量拆成 x/y/z（或 2 个）独立输入框，避免「2.2, 0.1, 0」一格里手填
    const n=a[key].length===3?3:2;
    const axes=['x','y','z'];
    const ins=a[key].slice(0,n).map((p,i)=>{
      const v=num(p);
      return `<input data-aa="${bucket}|${esc(key)}" data-vec${n}="1" data-vidx="${i}" value="${esc(v)}" data-orig="${esc(v)}" aria-label="${label} ${axes[i]||i}">`;
    }).join('');
    return `<div><label title="${esc(tip)}">${label}<span class="hint"> 原 ${esc(val)}</span></label>
      <span class="vec${n}">${ins}</span></div>`;
  }
  return `<div><label title="${esc(tip)}">${label}<span class="hint"> 原 ${esc(val)}</span></label>
    <input data-aa="${bucket}|${esc(key)}" value="${esc(val)}" data-orig="${esc(val)}"></div>`;
}

/* 气动的两套方言（后端 air_aero_info 自动识别）：
 *   旧：顶层 Areas/Focus + Aerodynamics/Stab|Fin|Fuselage（Me-262 那类，518 架）
 *   新：Aerodynamics/WingPlane 系（A-10 全系 / I-16 / Bf-110 / 多数喷气与直升机，1144 架）
 * 两套不通用，这里按实际读到的字段渲染，读不到的组自动不出现。 */
function airAeroHtml(){
  const groups=[
    // ---- 旧方言
    ['舵面效率 · 操纵灵敏度（顶层）','top',['AileronEffectiveSpeed','RudderEffectiveSpeed','ElevatorsEffectiveSpeed','AileronPowerLoss','RudderPowerLoss','ElevatorPowerLoss','AileronSens','RudderSens','ElevatorSens']],
    ['舵面偏转限位（顶层）','top',['AileronAngles','ElevatorAngles','RudderAngles']],
    ['安定面 / 垂尾几何（顶层）','top',['Wingspan','Length','StabWidth','FinHeight','SweptWingAngle','WingTaperRatio','WingAngle','StabAngle','KeelAngle']],
    ['面积 Areas（旧）','areas',['Aileron','Stabilizer','Elevator','Keel','Rudder','Fuselage']],
    ['焦点 Focus（旧）','focus',['Stabilizer','Keel','Rudder','FocusOffset','WingV']],
    ['气动 Aerodynamics（旧标量）','aerodynamics',['OswaldsEfficiencyNumber','lineClCoeff','StabFlowInertia','VertStabFlowInertia','DownwashType','DownwashCoeff','ClToCmCoeff']],
    ['水平安定面 Stab 系数（旧）','stab',['OswaldsEfficiencyNumber','lineClCoeff','Cl0','alphaCritHigh','alphaCritLow','ClCritHigh','ClCritLow','CdMin','AfterCritParabAngle','AfterCritDeclineCoeff']],
    ['垂尾 Fin 系数（旧）','fin',['OswaldsEfficiencyNumber','lineClCoeff','Cl0','alphaCritHigh','alphaCritLow','ClCritHigh','ClCritLow','CdMin','AfterCritParabAngle','AfterCritDeclineCoeff']],
    ['机身 Fuselage 系数（旧）','fuselage',['OswaldsEfficiencyNumber','lineClCoeff','Cl0','alphaCritHigh','alphaCritLow','ClCritHigh','ClCritLow','CdMin','AfterCritParabAngle','AfterCritDeclineCoeff']],
    // ---- 新方言（Aerodynamics/WingPlane 系）
    ['机翼 WingPlane','wing',['Span','SweptAngle','TaperRatio','Angle','VAngle','SpinCdloss','SpinClloss','DownwashType','DownwashCoeff']],
    ['机翼面积 WingPlane/Areas','wingAreas',['LeftIn','LeftMid','LeftOut','RightIn','RightMid','RightOut','Aileron']],
    ['机翼焦点 WingPlane/Arm','wingArm',['Arm','ClToCmCoeff','SineAosMultiplier','VFocusMultiplier','AoaShift']],
    ['机身 FuselagePlane','fusplane',['Span','Angle','Arm']],
    ['机身面积 FuselagePlane/Areas','fusplaneAreas',['Main']],
    ['水平安定面 HorStabPlane','horstab',['Span','Angle','Arm','FlowInertia','ClockWiseAOA']],
    ['平尾面积 HorStabPlane/Areas','horstabAreas',['Main','Elevator']],
    ['垂直安定面 VerStabPlane','verstab',['Span','Angle','Arm','FlowInertia','SlipStreamDistance']],
    ['垂尾面积 VerStabPlane/Areas','verstabAreas',['Main','Rudder']],
    ['副翼 Ailerons','ailerons',['AnglesRoll','AnglesPitch','AnglesYaw','Sensitivity','ArcadeSensitivityMultiplier','SensitivityWingAoa']],
    ['升降舵 Elevator','elevator',['AnglesRoll','AnglesPitch','AnglesYaw','Sensitivity','ArcadeSensitivityMultiplier','SensitivityWingAoa']],
    ['方向舵 Rudder','rudder',['AnglesRoll','AnglesPitch','AnglesYaw','Sensitivity','ArcadeSensitivityMultiplier','SensitivityWingAoa']],
  ];
  return groups.map(([title,bucket,keys])=>{
    const cells=keys.map(k=>airAeroRow(bucket,k)).filter(Boolean).join('');
    return cells?`<div class="agrp"><div class="agrp-head"><b>${esc(title)}</b></div>
      <div class="kv">${cells}</div></div>`:'';
  }).join('');
}

/* 当前气动格式标签（让玩家知道自己在改哪套方言） */
function airAeroDialectHtml(a){
  a=a||{};
  if(a.hasWingPlane&&a.hasClassic){
    return `<span class="tag ok" title="该机同时有旧格式（顶层 Areas/Focus）和新格式（Aerodynamics/WingPlane）两套数据，页面里两组都会显示；新格式通常是实际生效的那套">气动格式：新旧混合</span>`;
  }
  if(a.hasWingPlane){
    return `<span class="tag ok" title="气动面在 Aerodynamics/WingPlane（WingPlane/FuselagePlane/HorStabPlane/VerStabPlane/Ailerons/Elevator/Rudder）里，不是顶层 Areas——这是本构建的主流格式（1144 架）">新格式气动（Aerodynamics/WingPlane）</span>`;
  }
  if(a.hasClassic){
    return `<span class="tag" title="气动面在顶层 Areas/Focus + Aerodynamics/Stab|Fin|Fuselage 里（Me-262 那类旧格式，518 架）">旧格式气动（顶层 Areas/Focus）</span>`;
  }
  return `<span class="tag bad" title="该机的气动文件里没有可识别的气动块（实测仅 3 架：dji_mavic_2 / h_81a_2 / i_180_event03）">该机无可识别的气动块</span>`;
}

function airFuelHtml(d){
  const f=d.fuel||{};
  if(f.maxFuelMass0==null&&!(f.tanks&&f.tanks.length)) return '';
  const tanks=(f.tanks||[]).map(t=>`
    <div><label title="油箱容量（kg，各箱之和应等于 MaxFuelMass0）">${esc(t.name)} 容量<span class="hint"> 原 ${num(t.capacity)}</span></label>
      <input data-fu-tank="${esc(t.name)}" value="${num(t.capacity)}" data-orig="${num(t.capacity)}">
      <span class="hint">${t.external?'外挂副油箱':'内置'}${t.priority!=null?' · 供油优先级 '+num(t.priority):''}</span></div>`).join('');
  return `<div class="card"><h3>出击油量 · 油箱容量 <span class="sub">来源 <code>${esc(d.fmBlk)}</code> 的 Mass 块</span></h3>
    <div class="alert info">出击界面选的「最低 / 20分钟 / 30分钟 / 满油」是<b>占总油量的比例</b>；
      真正决定油量的是 <code>Mass/MaxFuelMass0</code>（满油总量，kg）和 <code>Mass/Parts/tankN_capacity</code>（各油箱，kg）。
      wpcost 里<b>没有</b>按挂载预设的油量数值（已 dump 确认：只有燃油牌号改装件与副油箱挂载）。</div>
    <div class="kv">
      <div><label title="满油总量（kg），即出击界面「满油」档的油量">MaxFuelMass0 满油总量（kg）<span class="hint"> 原 ${num(f.maxFuelMass0)}</span></label>
        <input data-fu="maxFuelMass0" value="${num(f.maxFuelMass0)}" data-orig="${num(f.maxFuelMass0)}"></div>
      ${tanks}
    </div>
    <div class="hint">空重 EmptyMass=${num(f.emptyMass)} kg · 起飞重量 Takeoff=${num(f.takeoff)} kg
      ${f.maxFlightTimeMinutes!=null?' · 满油续航 maxFlightTimeMinutes='+num(f.maxFlightTimeMinutes)+' min':''}
      · 分箱供油 SeparateFuelTanks=${f.separateFuelTanks?'是':'否'}</div>
  </div>`;
}

function airGroupsHtml(groups){
  return groups.map(g=>{
    const mat=g.material;
    let mh='';
    if(mat&&mat.kind==='armor'){
      const mi=(k,l)=>mat[k]!==undefined
        ?`<span class="matf"><label>${l}</label><input data-mat="${esc(mat.name)}" data-mf="${k}" value="${num(mat[k])}" data-orig="${num(mat[k])}"></span>`:'';
      mh=`<span class="tag">${esc(mat.name)}</span>${mi('armorThickness','物理厚度')}${mi('armorThrough','等效抗穿')}${mi('armorQuality','质量')}${mi('genericArmorQuality','通用质量')}`;
    }else if(mat&&mat.kind==='composite'){
      mh=`<span class="tag">${esc(mat.name)}</span><span class="hint">复合：${esc(Object.entries(mat.mix).map(([k,v])=>k+' '+v).join(' + '))}</span>`;
    }else{
      mh=`<span class="tag bad">${esc(g.group)}</span><span class="hint">材质库中无此键</span>`;
    }
    const rows=g.parts.map(p=>`
      <tr><td class="pname">${esc(p.name)}</td><td>${esc(p.cn||airCn(p.name))}</td>
        ${HAS_PART3D?`<td class="hint">${esc(p.where||'—')}</td><td>${part3dTag(p)}</td>`:''}
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="hp" value="${num(p.hp)}" data-orig="${num(p.hp)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="genericDamageMult" value="${num(p.genericDamageMult)}" data-orig="${num(p.genericDamageMult)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="fireProtectionHp" value="${num(p.fireProtectionHp)}" data-orig="${num(p.fireProtectionHp)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="armorThickness" value="${num(p.armorThickness)}" data-orig="${num(p.armorThickness)}" title="该部件自身的物理厚度（强度）；空=不改"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="armorClass" value="${esc(p.armorClass||'')}" data-orig="${esc(p.armorClass||'')}" title="该部件覆盖的装甲类（材质类名）；空=不改"></td>
      </tr>`).join('');
    return `<div class="agrp"><div class="agrp-head">${mh}<span class="sp"></span><span class="hint">${g.parts.length} 部件</span></div>
      <table><thead><tr><th>部件</th><th>部位</th>${HAS_PART3D?`<th title="该部件在飞机上的位置（按部件名推断）">位置</th><th title="3D 里有没有这个部件的独立网格">3D</th>`:''}<th>hp</th><th>伤害倍率</th><th>防火HP</th><th>强度</th><th>材质类</th><th title="${esc(I18N.t('ui.text.10639'))}">等效（材质级·全局）</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
  }).join('');
}

function payRow(p){
  const hasSw=Object.keys(p.sum_weapons||{}).length>0;
  let role=hasSw?'挂载预设':'挂点定义';
  if(!p.isWeaponForCustomSlot&&!hasSw) role='默认预设';
  const roleTip=role==='挂载预设'?'含 sum_weapons 弹药计数的可挂载预设':role==='挂点定义'?'自定义挂点（isWeaponForCustomSlot）':'系统默认预设（无 sum_weapons、无自定义挂点）';
  const tags=`<span class="tag" title="${esc(roleTip)}">${esc(role)}</span>
    ${p.weaponmask!=null?`<span class="tag">mask ${num(p.weaponmask)}</span>`:''}
    ${p.reqModification?`<span class="tag ok">需改装 ${esc(p.reqModification)}</span>`:''}`;
  const scalar=(key,label,int)=>
    `<div><label title="${esc(PAY_TIP[key]||label)}">${esc(label)}</label>
      <input data-pay="${esc(p.name)}|${esc(key)}" ${int?'data-int="1"':''}
        value="${num(p[key])}" data-orig="${num(p[key])}" title="${esc(PAY_TIP[key]||label)}"></div>`;
  // 弹药计数（sum_weapons）：载弹量的权威字段，折叠展示避免页面过杂
  const swKeys=Object.keys(p.sum_weapons||{});
  const swCells=swKeys.map(k=>{
    const v=p.sum_weapons[k];
    return `<div><label class="mono" title="${esc(k)}（sum_weapons 键）">${esc(wname(k,k))}</label>
      <input data-pay="${esc(p.name)}|sum_weapons|${esc(k)}" data-int="1"
        value="${num(v)}" data-orig="${num(v)}" title="改这个数 = 该类弹药的载弹量（挂载清单里的弹数）"></div>`;
  }).join('');
  const swGroup=swCells
    ?`<details class="fold" ${swKeys.length<=4?'open':''}><summary>弹药计数 sum_weapons（载弹量）· ${swKeys.length} 类</summary>
      <div class="kv">${swCells}</div></details>`:'';
  const econFields=[
    p.value!=null?scalar('value','value（银狮）',true):'',
    p.maxCount!=null?scalar('maxCount','maxCount（备弹组数）',true):'',
    p.reqModification!=null?scalar('reqModification','reqModification（需改装）',false):'',
  ].join('');
  const econGroup=econFields
    ?`<details class="fold"><summary>经济 / 备弹组数</summary><div class="kv">${econFields}</div></details>`:'';
  return `<div class="agrp"><div class="agrp-head"><b class="mono" title="${esc(p.name)}">${esc(wname(p.name,p.name))}</b>${tags}
    <span class="sp"></span>
    ${p.totalBombCount!=null?`<span class="tag" title="${esc(PAY_TIP.totalBombCount)}">${num(p.totalBombCount)} 弹</span>`:''}
    ${p.totalBombRocketMass!=null?`<span class="hint" title="${esc(PAY_TIP.totalBombRocketMass)}">${num(p.totalBombRocketMass)} kg</span>`:''}</div>
    <div class="kv">
      ${scalar('weaponmask','weaponmask（分组）',true)}
      ${p.totalBombCount!=null?scalar('totalBombCount','totalBombCount（总弹数）',true):''}
      ${p.totalBombRocketMass!=null?scalar('totalBombRocketMass','totalBombRocketMass（挂载质量 kg）',true):''}
      ${p.totalNapalmBombMass!=null?scalar('totalNapalmBombMass','totalNapalmBombMass（凝固汽油 kg）',true):''}
    </div>
    ${swGroup}
    ${econGroup}
  </div>`;
}

function payloadHtml(presets){
  if(!presets||!presets.length) return '<div class="hint">wpcost 里没有挂载预设（该机无外部挂载）。</div>';
  const order=presets.slice().sort((a,b)=>{
    const r=x=>x.isWeaponForCustomSlot?2:(Object.keys(x.sum_weapons||{}).length?1:0);
    return r(a)-r(b)||a.name.localeCompare(b.name);
  });
  return order.map(payRow).join('');
}

function skinMatHtml(d){
  const sm=d.skinMaterials||{materials:[],composites:[]};
  const bases=sm.materials.map(m=>{
    const mat=m.material;
    if(!mat||mat.kind!=='armor') return '';
    const mi=(k,l)=>mat[k]!==undefined
      ?`<span class="matf"><label>${l}</label><input data-mat="${esc(mat.name)}" data-mf="${k}" value="${num(mat[k])}" data-orig="${num(mat[k])}"></span>`:'';
    return `<div class="agrp"><div class="agrp-head"><span class="tag bad">全局生效</span><span class="tag">${esc(mat.name)}</span>${mi('armorThickness','物理厚度')}${mi('armorThrough','等效抗穿')}</div></div>`;
  }).join('');
  const comps=sm.composites.map(c=>{
    const mi=(c.material&&c.material.mix)||{};
    const cells=Object.entries(mi).map(([k,v])=>
      `<span class="matf"><label>${esc(k)}</label><input data-mix="${esc(c.name)}|${esc(k)}" value="${num(v)}" data-orig="${num(v)}" title="${esc(I18N.t('ui.text.10680',{t1:k}))}"></span>`).join('');
    return `<div class="agrp"><div class="agrp-head"><span class="tag bad">全局生效</span><span class="tag">${esc(c.name)}</span>${cells}
      <span class="sp"></span><span class="hint">${esc(I18N.t('ui.text.10681'))}</span></div></div>`;
  }).join('');
  return (bases||comps)?`${bases}${comps}`:'<div class="hint">该机无蒙皮材质</div>';
}

function matEqText(mat){
  // 等效/防护只在**材质级**存在（armorclasses.blk，全局）；部件节点本身没有等效字段。
  if(!mat) return '';
  if(mat.kind==='composite') return Object.entries(mat.mix||{}).map(([k,v])=>k+' '+v).join(' + ');
  const bits=[];
  if(mat.armorThickness!=null) bits.push(I18N.t('ui.text.10636',{t1:num(mat.armorThickness)}));
  if(mat.armorThrough!=null) bits.push(I18N.t('ui.text.10637',{t1:num(mat.armorThrough)}));
  if(mat.armorQuality!=null) bits.push(I18N.t('ui.text.10638',{t1:num(mat.armorQuality)}));
  return bits.join(' · ');
}

function airSkinPartsHtml(groups){
  return groups.map(g=>{
    const eq=matEqText(g.material);
    const rows=g.parts.map(p=>`
      <tr><td class="pname">${esc(p.name)}</td><td>${esc(p.cn||airCn(p.name))}</td>
        ${HAS_PART3D?`<td class="hint">${esc(p.where||'—')}</td><td>${part3dTag(p)}</td>`:''}
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="hp" value="${num(p.hp)}" data-orig="${num(p.hp)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="genericDamageMult" value="${num(p.genericDamageMult)}" data-orig="${num(p.genericDamageMult)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="fireProtectionHp" value="${num(p.fireProtectionHp)}" data-orig="${num(p.fireProtectionHp)}"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="armorThickness" value="${num(p.armorThickness)}" data-orig="${num(p.armorThickness)}" title="该部件自身的物理厚度（强度）；空=不改"></td>
        <td><input data-ap="${esc(g.group)}|${esc(p.name)}" data-af="armorClass" value="${esc(p.armorClass||'')}" data-orig="${esc(p.armorClass||'')}" title="该部件覆盖的装甲类（材质类名）；空=不改"></td>
        <td class="hint" title="${esc(I18N.t('ui.text.10639'))}">${esc(eq||'—')}</td>
      </tr>`).join('');
    return `<div class="agrp"><div class="agrp-head"><span class="tag">${esc(g.group)}</span><span class="sp"></span><span class="hint">${g.parts.length} 部件</span></div>
      <table><thead><tr><th>部件</th><th>部位</th>${HAS_PART3D?`<th title="该部件在飞机上的位置（按部件名推断）">位置</th><th title="3D 里有没有这个部件的独立网格">3D</th>`:''}<th>hp</th><th>伤害倍率</th><th>防火HP</th><th>强度</th><th>材质类</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }).join('');
}

function airHeadHtml(d){
  // 只出「飞机名 + unit」标题。原来这里硬编码了「装甲是材质类」的说明，
  // 而本函数被挂载页 / 弹药页 / 动力页共用 → 那几页顶部都挂着一块装甲说明（用户反馈「多余的说明框」）。
  // 装甲说明现在只放在 renderAirArmor 的装甲卡片里。
  return `<div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)}</span></h3></div>`;
}

/* 飞机三个页签共用的懒加载：AIR 没读到就先取一次再重画 */
function loadAirThen(render){
  if(!AIR){
    const _uid=curUnit, _seq=_openSeq;
    $('#tabbox').innerHTML='<div class="hint">读取飞机数据中…</div>';
    api('/api/air/'+encodeURIComponent(_uid)).then(a=>{
      if(_seq!==_openSeq || curUnit!==_uid) return;      // 期间已切走 → 丢弃
      if(!a || a.error){$('#tabbox').innerHTML='<div class="alert">'+esc((a&&a.error)||'读取失败')+'</div>';return}
      if(a.unit && String(a.unit)!==String(curUnit)) return;
      AIR=a;render();
    }).catch(e=>{ if(_seq!==_openSeq||curUnit!==_uid) return; toast('飞机数据读取失败：'+esc((e&&e.message)||e),8000,true); });
    return false;
  }
  return true;
}

function renderAirArmor(){
  if(!loadAirThen(renderAirArmor)) return;
  const d=AIR;
  const armG=d.armor.groups.filter(g=>g.section==='armor');
  const skinG=d.armor.groups.filter(g=>g.section!=='armor');
  // 问题 8：服务端给了部件的 in3d/where 才显示「位置 / 3D」两列
  HAS_PART3D=(d.armor.groups||[]).some(g=>(g.parts||[]).some(p=>p && ('in3d' in p)));
  $('#tabbox').innerHTML=airHeadHtml(d)+AIR_ARMOR_NOTE+`
  <div class="card" id="airInnerCard"><h3>${esc(I18N.t('ui.text.10878'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10879'))}</div>
    <div id="airEnginesBrief"></div>
    <label style="display:flex;gap:6px;align-items:center;margin:8px 0">
      <input type="checkbox" id="airStructOnly"> <span>${esc(I18N.t('ui.text.10876'))}</span>
      <span class="hint">${esc(I18N.t('ui.text.10877'))}</span>
    </label>
    <div id="airInnerParts">${airSkinPartsHtml(d.armor.groups||[])}</div>
  </div>
  <div class="card"><h3>${esc(I18N.t('ui.text.10630'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10631'))}</div>
    <input id="airPartQ" placeholder="${esc(I18N.t('ui.text.10632'))}" style="width:100%;margin:0 0 8px">
    <div id="airPartAll">${airSkinPartsHtml(d.armor.groups||[])}</div>
  </div>
  <div class="card"><h3>装甲区 · DamageParts（防护材质）</h3>
    ${armG.length?airGroupsHtml(armG):'<div class="hint">该机 DamageParts 没有 armor/steel/glass 防护材质组（纯蒙皮机）。</div>'}
  </div>
  <div class="card"><h3>损伤区 · 蒙皮等效厚度 + 部件 HP</h3>
    <div class="alert info"><b class="tag bad">改蒙皮材质 = 全局生效</b>（材质库
      <code>gamedata/flightmodels/dm/armorclasses.blk</code>，改一处影响所有用该材质的飞机）。
      物理厚度 / 等效抗穿在下方每个材质里直接改；复合材质（c_dural3/c_dural7）由基础材质按比例合成。</div>
    ${skinMatHtml(d)}
    <details class="fold"><summary>部件 hp / 伤害倍率 / 防火HP（本机 blk，非全局）</summary>
    ${skinG.length?airSkinPartsHtml(skinG):'<div class="hint">无蒙皮/结构组</div>'}
    </details>
  </div>`;
  bindAirInputs();
  // 发动机简报（fm 数据；改数值去「动力」页）
  (function(){
    const box=$('#airEnginesBrief'); if(!box) return;
    const e=d.engines||{};
    const arr=Array.isArray(e)?e:(Array.isArray(e.list)?e.list:(Array.isArray(e.engines)?e.engines:null));
    let html='';
    if(arr&&arr.length){
      html=arr.map(it=>{
        const nm=it.name||it.key||it.engine||'';
        const pw=(it.power!=null?it.power:(it.Power!=null?it.Power:null));
        return `<div class="hint">发动机 ${esc(nm)}${pw!=null?` · ${esc(String(pw))} hp`:''}</div>`;
      }).join('');
    }else{
      const keys=Object.keys(e||{}).slice(0,6);
      html=keys.length?`<div class="hint">发动机参数：${keys.map(k=>esc(k)).join(' / ')}（详见「动力」页）</div>`:'<div class="hint">未读到发动机数据</div>';
    }
    box.innerHTML=html;
  })();
  const so=$('#airStructOnly');
  const _structRe=/(spar|cable|control|longeron|stringer|wire|rod)/i;
  const applyStruct=()=>{
    const on=!!(so&&so.checked);
    $$('#airInnerParts tr').forEach(tr=>{
      tr.style.display = (!on || _structRe.test(tr.textContent||'')) ? '' : 'none';
    });
  };
  if(so) so.onchange=applyStruct;
  applyStruct();
  const pq=$('#airPartQ');
  if(pq){
    pq.oninput=()=>{
      const q=String(pq.value||'').trim().toLowerCase();
      $$('#airPartAll tr').forEach(tr=>{
        if(!q){ tr.style.display=''; return; }
        tr.style.display = tr.textContent.toLowerCase().includes(q) ? '' : 'none';
      });
      $$('#airPartAll .agrp').forEach(box=>{
        const any=[...box.querySelectorAll('tr')].some(tr=>tr.style.display!=='none');
        box.style.display=any?'':'none';
      });
    };
  }
}

function _hpDelBtn(it, h){
  const slot = h.kind==='slot' ? h.index : (h.name||'');
  return `<button class="hp-del" data-hp-del="${esc(it.blk||'')}" data-hp-slot="${esc(slot)}" data-hp-kind="${esc(h.kind)}" title="删除这个挂载">×</button>`;
}

function _hpChip(it){
  const cat=it.category||'other';
  const lenTag=it.length!=null?` <span class="hint">L${num(it.length)}m</span>`:'';
  const disp = it.cnName || wname(it.name, it.categoryCn);
  const ico = it.icon ? `<img class="hp-ico" src="/api/icon/${encodeURIComponent(it.icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">` : '';
  return `<span class="hp-chip ${esc(cat)}" title="${esc(it.blk||'')}${it.categoryCn?(' · '+esc(it.categoryCn)):''}${it.length!=null?(' · 长 '+num(it.length)+'m'):''}">${ico}${esc(disp)}${it.bullets!=null?(' ×'+num(it.bullets)):''}${lenTag}</span>`;
}

function rackDragEditorHtml(it){
  const ownVal=(it.ownDragCx!=null)?num(it.ownDragCx):'';
  const ref=it.ref;
  const refVal=(ref&&ref.dragCx!=null)?num(ref.dragCx):'';
  const own=`<div class="mag" style="margin:4px 0"><span class="hint">挂架阻力 dragCx（container 顶层，空 = 未单独设置，实际阻力由引用弹药决定）</span>
    <input data-rack-cx="${esc(it.path||it.blk||'')}" value="${ownVal}" data-orig="${ownVal}" placeholder="${refVal?('同引用弹药 '+refVal):'无'}">
  </div>`;
  const refHtml=ref&&ref.blk?`<div class="mag" style="margin:4px 0"><span class="hint">引用武器阻力 dragCx（<span class="mono">${esc(ref.blk)}</span>）</span>
    <input data-ref-cx="${esc(ref.blk)}" value="${refVal}" data-orig="${refVal}" placeholder="无">
  </div>`:'';
  return own+refHtml;
}

function hpTierMeta(hs){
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

function hpBuildInfo(hs){
  const m={};
  const add=it=>{ if(it&&it.blk&&!m[it.blk]) m[it.blk]=it; };
  for(const h of (hs||[])){
    if(h.kind!=='slot') continue;
    (h.items||[]).forEach(add);
    (h.presets||[]).forEach(p=>(p.items||[]).forEach(add));
  }
  return m;
}

function hpItemName(it, blk){
  return (it&&(it.cnName||it.name))||wname(blk,blk)||(blk?blk.split('/').pop().replace(/\.blk$/,''):'');
}

function hpItemIcon(it, blk){
  return (it&&it.icon)||(blk?blk.split('/').pop().replace(/\.blk$/,''):'');
}

// 悬停卡：按类别（导弹/火箭 / 炸弹 / 吊舱）显示字段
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

// 展开视图：某个预设编组在所有挂点上的明细（按 slot.order 排，空挂点也列出来）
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
    const n=(a&&a.blks&&a.blks.length>1)?a.blks.length:1;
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

// 综合图矩阵：15 列（+7..-7），行 = 预设编组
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
      if(!s){ cells.push('<td class="hp-mx-gray"></td>'); continue; }
      const a=assn[s.index];
      const blk=(a&&a.blks&&a.blks[0])||'';
      const it=blk?HP_INFO[blk]:null;
      const n=(a&&a.blks&&a.blks.length>1)?a.blks.length:1;
      if(a&&blk){
        const icon=hpItemIcon(it,blk);
        cells.push(`<td class="hp-mx-cell hp-mx-hit" data-hp-blk="${esc(blk)}" data-hp-n="${n}" data-hp-preset="${esc(p.name||'')}">
          <div class="hp-mx-body"><img src="/api/icon/${encodeURIComponent(icon)}" loading="lazy" alt="" onerror="this.style.visibility='hidden'">
            <div class="hp-mx-ops"><button class="sm ghost" data-hp-add-more="${esc(p.name||'')}" data-ammo="${esc(blk)}" data-slot="${s.index ?? ''}" data-preset="${esc(a.preset||'')}" title="${esc(I18N.t('ui.text.10640',{t1:hpItemName(it,blk),t2:(s.index??'')}))}">＋1</button><button class="sm danger" data-hp-set-ammo="${esc(p.name||'')}" data-ammo="${esc(blk)}" data-delta="-1" data-slot="${s.index ?? ''}" data-preset="${esc(a.preset||'')}" title="${esc(I18N.t('ui.text.10641',{t1:hpItemName(it,blk),t2:(s.index??'')}))}">－1</button></div>
            <div class="hp-mx-cap" style="font-size:10px;line-height:1.15;max-width:72px;margin:2px auto 0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;opacity:.85" title="${esc(hpItemName(it,blk))}">${esc(hpItemName(it,blk))}${n>1?(' ×'+n):''}</div></div></td>`);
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

function hardpointRow(h){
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
    ?`<div class="hint" style="margin:2px 0">wpcost 可挂清单：${Object.entries(h.customKeys).filter(([k])=>/^[a-z0-9_]/.test(k)).map(([k,v])=>esc(k)+' ×'+num(v)).join(' · ')}</div>`:'';
  // 旧格式预设（weaponPresets/<名>.blk）里是「第 N 个挂点选它的哪个 WeaponPreset」，这里还原出来给人看
  const assigns=(h.assignments&&h.assignments.length)
    ?`<div class="hint" style="margin:2px 0 4px">${h.assignments.map(a=>`挂点 #${a.slot} ← ${esc(wname(a.preset,a.preset))}${a.blks.length>1?' ×'+a.blks.length:''}`).join(' · ')}</div>`:'';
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
    ? `<div class="hint" style="margin:2px 0">${depList.slice(0,8).map(p=>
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
      ${h.reqModification?`<div class="hint" style="margin:2px 0">需改装 ${esc(h.reqModification)}</div>`:''}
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

function hardpointsHtml(m,d){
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

function hpSmooth(pts, passes){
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

/* 按当前 k/tx/ty 更新图形变换与钉层（钉/字保持固定像素大小，放大不糊不膨胀） */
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
      const lab=p.label===''?'':`<text x="${x.toFixed(1)}" y="${(y-7).toFixed(1)}" text-anchor="middle" font-size="9.5" fill="${p.bad?'#b42318':'#334155'}">${esc(p.label)}</text>`;
      return `<g class="hp-pin" data-mk="${esc(p.key)}" data-i="${p.i}">
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${p.bad?5.2:4.6}" fill="${p.color}" stroke="#fff" stroke-width="1.2"/>${lab}</g>`;
    }).join('');
  }
  const pj=svg.closest('.hp-proj');
  const zv=pj&&pj.querySelector('.hp-zoomv');
  if(zv) zv.textContent=Math.round(s.k*100)+'%';
}

function hpBindView(kind, svg){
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

async function renderHardpointMap(unit,hs){
  const box=$('#hp-map');
  if(!box) return;
  box.innerHTML='<div class="hint" style="padding:10px">读取 3D 正投影…</div>';
  let g;
  try{ g=await api('/api/airhardpoints/'+encodeURIComponent(unit)); }
  catch(e){ box.innerHTML='<div class="hint" style="padding:10px">投影加载失败</div>'; return; }
  if(g.error || !g.outline || g.outline.length<3){
    box.innerHTML='<div class="hint" style="padding:10px">该机无轮廓/挂点坐标，退回分组列表。</div>'; return;
  }
  const ms = g.markers || [];
  const color=m=>{const c=(m.items&&m.items[0]&&m.items[0].category)||'';return c.startsWith('missile')?'#f59e0b':(c==='bomb'?'#dc2626':(c==='rocket'?'#0ea5e9':(c==='drop_tank'?'#64748b':'#16a34a')))};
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
      color:conflict.has(i)?'#dc2626':color(m),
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
        <g class="hp-shape">${pts.length?`<polygon points="${poly}" fill="#e2e8f0" stroke="#94a3b8" stroke-width="1.3"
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
    ? `<div class="alert" style="margin-top:8px">⚠ <b>挂点冲突</b>：${[...conflict].map(i=>esc(ms[i].index!=null?('挂点 '+ms[i].index):ms[i].name)).join('、')}
       的弹药过长，会压到相邻挂点（红区）——挂载预设里这些挂点应互斥，只挂其中一个。</div>`
    : `<div class="hint" style="margin-top:6px">无挂点冲突（长弹药未压到相邻挂点）</div>`);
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

function newHardpointAmmoDialog(slotIndex, groupName){
  const d=M;
  const slotLabel = slotIndex==null ? '（预设挂点）' : slotIndex;
  $('#dlg').innerHTML=`<h3>给挂点 ${esc(String(slotLabel))} 自由挂载弹药</h3>
    <div class="alert info">从<b>全局弹药库</b>选任意导弹/火箭/炸弹 → 复制该武器文件（改名加 <code>_user</code>）→ 挂到挂点。
      ① aces 新增武器文件；② aces 机体 WeaponSlots/weapon_presets 追加预设；③ char wpcost 追加 custom 条目。全部只进内存，装机才落盘。</div>
    <div class="toolbar"><input id="ha_q" placeholder="搜索弹药名" style="width:260px">
      <span class="hint" id="ha_cnt">读取全局弹药库…</span></div>
    <div id="ha_list" style="max-height:280px;overflow:auto"><div class="hint">读取中…</div></div>
    <div class="kv" style="margin-top:8px">
      <div><label>新 id（留空=源名_user）</label><input id="ha_id" style="width:100%"></div>
    </div>
    <div class="foot"><label class="hint" style="margin-right:auto;display:flex;gap:4px;align-items:center"
        title="${esc(I18N.t('ui.text.10929'))}"><input type="checkbox" id="ha_force"> ${esc(I18N.t('ui.text.10928'))}</label>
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
  const overLen=it=>!forceOn() && slotMaxLen!=null && it && it.length!=null && it.length > slotMaxLen*1.02;
  const renderList=()=>{
    const q=($('#ha_q').value||'').trim().toLowerCase();
    const shown=allItems.filter(it=>!q || (it.name||'').toLowerCase().includes(q) || (it.stem||'').toLowerCase().includes(q));
    const boxes=CATS.map(c=>{
      const items=shown.filter(it=>it.cat===c.id);
      // 「玩家自制武器」分类常显，空的时候给一个入口
      if(!items.length){
        if(c.id==='mod') return `<details class="ammo-drawer" open><summary>${c.icon} ${c.cn} <span class="cnt">0 个</span></summary>
          <div class="hint" style="padding:6px 8px">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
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
    $$('#ha_list button[data-pick]').forEach(b=>b.onclick=()=>{
      const it=allItems.find(x=>x.blk===b.dataset.pick);
      if(overLen(it) && !forceOn()){
        /* 允许但提示：超限挂载可能穿模，确认后才选中（原生 confirm 不是 DOM → 必须走 I18N.t）；
           勾选「强制挂载」时跳过该提示，直接放行。 */
        if(!confirm(I18N.t('ui.text.10028',{t1:num(slotMaxLen),t2:num(it.length)}))) return;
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
    const j=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit:curUnit,blk:sel.blk,newId,slotIndex,force:forceOn()}]});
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

function presetAddAmmoDialog(presetName, slotIndex){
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

function bindHardpoints(){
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
        if(d.hpSetAmmo){
          const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:d.hpSetAmmo,ammo:d.ammo,delta:Number(d.delta)||0,slot:d.slot,preset:d.preset}]});
          if(j.ok){appliedChanges++;updateDirtyBadge();toast((Number(d.delta)>0?'已增加':'已移除')+'弹药',4000);reloadAirPayload();}
          else toast('失败：'+esc(j.results?.[0]?.error||j.error));
          return;
        }
        if(d.hpAddMore){
          const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:d.hpAddMore,ammo:d.ammo,delta:1,slot:d.slot,preset:d.preset}]});
          if(j.ok){appliedChanges++;updateDirtyBadge();toast('已增加弹药',4000);reloadAirPayload();}
          else toast('失败：'+esc(j.results?.[0]?.error||j.error));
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
  // 综合图：删一枚 / 加一枚（preset_group_set_ammo delta ±1）
  $$('#tabbox button[data-hp-set-ammo]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:btn.dataset.hpSetAmmo,ammo:btn.dataset.ammo,delta:Number(btn.dataset.delta)||0,slot:btn.dataset.slot,preset:btn.dataset.preset}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast((Number(btn.dataset.delta)>0?'已增加':'已移除')+'弹药',4000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  });
  $$('#tabbox button[data-hp-add-more]').forEach(btn=>btn.onclick=async e=>{
    e.preventDefault(); e.stopPropagation();
    const j=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:btn.dataset.hpAddMore,ammo:btn.dataset.ammo,delta:1,slot:btn.dataset.slot,preset:btn.dataset.preset}]});
    if(j.ok){appliedChanges++;updateDirtyBadge();toast('已增加弹药',4000);reloadAirPayload();}
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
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
    if(!confirm(n?('删除整个预设编组（含 '+n+' 个挂载）？'):'删除这个空的预设编组？')) return;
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
    if(!confirm('删除这个挂载？\n'+blk)) return;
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

function replaceAmmoDialog(oldBlk, slot, kind){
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
          <div class="hint" style="padding:6px 8px">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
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

function rackSetAmmoDialog(rackBlk){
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
          <div class="hint" style="padding:6px 8px">还没有自制武器。<button class="sm" onclick="customWeaponDialog()">＋ 自制一件</button></div></details>`;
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

/* 单独入口「改挂架」：先选一个复合挂架，下一步换它引用的弹药。
   后端 rack_set_ammo 不做兼容性校验；改的是挂架文件本身，同型号挂架全局生效。 */
/* 一键套娃：①选挂架 ②选套娃次数 ③选目标导弹 → 后端 nest_rack 一次做完
   （逐层套容器 + 每挂点独立副本 + 新建编组 + wpcost 登记；不动原厂 default 编组）。 */
async function nestRackDialog(){
  const d=M||{};
  const slots=((d.hardpoints||[]).filter(h=>h.kind==='slot')||[]).map(h=>h.index).filter(x=>x!=null);
  if(!slots.length){ toast(I18N.t('ui.text.10720')); return; }
  let racks=[];
  try{
    const lib=await api('/api/rack-library');
    (lib.groups||[]).forEach(g=>(g.subs||[]).forEach(su=>(su.racks||[]).forEach(r=>racks.push(r))));
  }catch(e){}
  if(!racks.length){ toast(I18N.t('ui.text.10721')); return; }
  if(!AMMO_CAT){ try{ AMMO_CAT=await api('/api/ammo-catalog'); }catch(e){ AMMO_CAT=null; } }
  const ammos=[], seen={};
  const walk=o=>{
    if(!o||typeof o!=='object') return;
    if(Array.isArray(o)){ o.forEach(walk); return; }
    if(o.blk){
      const c=String(o.category||'');
      if((c==='rocket'||c.startsWith('missile')||c==='guided_bomb') && !seen[o.blk]){
        seen[o.blk]=1; ammos.push(o);
      }
    }
    (o.groups||[]).forEach(walk); (o.countries||[]).forEach(walk); (o.subs||[]).forEach(walk); (o.items||[]).forEach(walk);
  };
  walk(AMMO_CAT||{});
  if(!ammos.length){ toast(I18N.t('ui.text.10733')); return; }
  const rackOpts=racks.slice(0,600).map(r=>{const rn=wname(r.blk, r.categoryCn||r.name||r.blk.split('/').pop()); const mn=r.ref&&r.ref.blk?wname(r.ref.blk, r.ref.name||''):''; return `<option value="${esc(r.blk)}">${esc(rn)}${mn?' · '+esc(mn):''}（×${num(r.bullets||1)}）</option>`}).join('');
  const ammoOpts=ammos.slice(0,600).map(a=>`<option value="${esc(a.blk)}">${esc(wname(a.blk,a.name||a.stem||''))}</option>`).join('');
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
        <input id="nr_group" style="width:100%" placeholder="zz_taowa_1"></div>
      <div style="grid-column:1/-1"><label class="rwr-switch"><input type="checkbox" id="nr_all" checked> ${esc(I18N.t('ui.text.10729'))}</label>
        <label style="margin-top:6px;display:block">${esc(I18N.t('ui.text.10728'))}</label>
        <input id="nr_slots" style="width:100%;margin-top:4px" placeholder="${esc(slots.join(','))}"></div>
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="nr_go">${esc(I18N.t('ui.text.10731'))}</button></div>`;
  $('#dlg').classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const all=$('#nr_all'), slotInp=$('#nr_slots');
  const syncAll=()=>{ slotInp.disabled=!!all.checked; if(all.checked) slotInp.value=slots.join(','); };
  all.onchange=syncAll; syncAll();
  $('#nr_layers').oninput=()=>{ const g=$('#nr_group'); if(g && !g.value.trim()) g.placeholder='zz_taowa_'+($('#nr_layers').value||0); };
  $('#nr_go').onclick=async()=>{
    const rackBlk=$('#nr_rack').value, ammoBlk=$('#nr_ammo').value;
    const layers=parseInt($('#nr_layers').value||'0',10)||0;
    if(layers<0||layers>5){ toast(I18N.t('ui.text.10734')); return; }
    let picked=slots;
    if(!all.checked){
      picked=String(slotInp.value||'').split(/[,\s]+/).map(x=>parseInt(x,10)).filter(x=>!isNaN(x)&&slots.includes(x));
      if(!picked.length){ toast(I18N.t('ui.text.10735')); return; }
    }
    const groupName=($('#nr_group').value||'').trim()||('zz_taowa_'+layers);
    const btn=$('#nr_go'); btn.disabled=true;
    try{
      const j=await post('/api/save',{changes:[{kind:'nest_rack',unit:curUnit,rackBlk,ammoBlk,layers,slots:picked,groupName}]});
      const r=(j.results||[])[0]||{};
      if(!j.ok||r.ok===false){ toast(I18N.t('ui.text.10736')+esc(r.error||j.error||''),12000,true); btn.disabled=false; return; }
      appliedChanges++;
      closeDlg();
      toast(I18N.t('ui.text.10722',{t1:r.group||groupName,t2:r.perSlotTotal||0,t3:picked.length,t4:r.total||0}),14000);
      await reloadAirPayload();
    }catch(e){ toast(I18N.t('ui.text.10736')+esc((e&&e.message)||e),12000,true); btn.disabled=false; }
  };
}

/* 爆反装饰装甲：把装饰品（attachable）的 DamageParts 换成真 ERA 防护字段，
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

async function rackEditDialog(){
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

/* 「修改」：原地弹窗显示该弹药的编辑器（导弹 / 炸弹），应用时只收集本弹窗里的输入 */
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

function newRackDialog(slotIndex, groupName){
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
    const j=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit:curUnit,blk:r.blk,newId,slotIndex}]});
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

async function reloadAirPayload(){
  AMMO_CAT=null;           // 挂载/删除会改 wpcost 挂载账本 → 弹药目录里的「已挂载」状态要重拉
  RACK_LIB=null;           // 新建/改挂架会改容器清单 → 「加挂架」列表必须重拉，否则看不到新挂架
  const m=await api('/api/ammo/'+encodeURIComponent(curUnit));
  if(!m.error){M=m;renderTab()}
}

function cmKindOf(name){
  return String(name||'').toLowerCase().includes('large')?'大口径干扰弹':'干扰弹';
}

function countermeasureHtml(c){
  const s=c.summary||{};
  const kind=cmKindOf(c.name);
  const fld=(key,label,int,unit)=>{
    const v=num(s[key]);
    return `<div><label title="${esc(CM_TIPS[key]||label)}">${esc(label)}${unit?` <span class="hint">(${unit})</span>`:''}</label>
      <input data-cm="${key}" data-cm-blk="${esc(c.blk)}" data-link="cm|${esc(c.blk)}|${key}" ${int?'data-int="1"':''} value="${v}" data-orig="${v}" placeholder="无"></div>`;
  };
  const mounts=(c.mounts||[]).map(mt=>
    `<span class="tag">挂点 ${mt.slotIndex!=null?mt.slotIndex:'—'}${mt.tier!=null?` tier ${mt.tier}`:''}${mt.preset?` · ${esc(mt.preset)}`:''}${mt.external?' · 外挂':''} 配额 ${num(mt.bullets)}</span>`).join('');
  const calMm=cmCalShow(s.caliber);
  const lenM=num(s.length);
  return `<div class="agrp">
    <div class="agrp-head"><b class="mono">${esc(wname(c.name,kind))}</b>
      ${kind==='大口径干扰弹'?'<span class="tag q">大口径干扰弹</span>':'<span class="tag">干扰弹</span>'}
      ${c.exists?'<span class="tag ok">已找到</span>':'<span class="tag bad">文件缺失</span>'}
      <span class="tag bad">全局生效</span>
      <span class="sp"></span>
      <span class="hint mono">${esc(c.path||c.blk)}</span></div>
    ${c.error?`<div class="hint" style="margin:4px 0">解析失败：${esc(c.error)}</div>`:''}
    <div class="kv">
      ${fld('bullets','数量 bullets（热焰弹+箔条）',true)}
      ${fld('bulletsCluster','每簇 bulletsCluster',true)}
      ${fld('shotFreq','发射频率 shotFreq',false,'发/秒')}
      ${fld('dragCx','阻力系数 dragCx',false)}
      ${fld('mass','质量 mass',false,'kg')}
      ${fld('reloadTime','装填时间 reloadTime',false,'s')}
      <div><label title="${esc(CM_TIPS.caliber)}">口径 caliber <span class="hint">(mm)</span></label>
        <input data-cm="caliber" data-cm-blk="${esc(c.blk)}" data-cm-mm="1" value="${calMm}" data-orig="${calMm}" placeholder="无"></div>
      <div><label title="${esc(CM_TIPS.length)}">长度 length <span class="hint">(m)</span></label>
        <input data-cm="length" data-cm-blk="${esc(c.blk)}" value="${lenM}" data-orig="${lenM}" placeholder="无"></div>
    </div>
    <div class="hint" style="margin-top:6px">该机挂载配额（只读）：${mounts||'（无挂载引用）'}</div>
  </div>`;
}

function countermeasuresHtml(m){
  const cms=(m&&m.countermeasures)||[];
  if(!cms.length) return '<div class="hint">该机没有干扰物发射器（countermeasure_*.blk）。</div>';
  const order=cms.slice().sort((a,b)=>{
    const ka=cmKindOf(a.name)==='大口径干扰弹'?1:0;
    const kb=cmKindOf(b.name)==='大口径干扰弹'?1:0;
    return ka-kb||a.name.localeCompare(b.name);
  });
  return order.map(countermeasureHtml).join('');
}

function renderAirPayload(){
  if(!loadAirThen(renderAirPayload)) return;
  const d=AIR;
  const renderBody=()=>{
    $('#tabbox').innerHTML=airHeadHtml(d)+
      hardpointsHtml(M,d)+
      loadoutLimitHtml(d)+
      `<div class="card"><h3>干扰物发射器 · 热焰弹/箔条 <span class="sub">countermeasure_*.blk（发射器文件，同型号共享）</span></h3>
      <div class="alert info"><b class="tag bad">改发射器文件 = 全局生效</b>（同型号共享）。
        各字段含义<b>悬停在输入框上</b>看 tooltip；<b>普通</b> ↔ <b>大口径</b>（发射器名含 <code>large</code>）已自动标注排序。</div>
      <div class="alert warn">${esc(I18N.t('ui.text.10921'))}</div>
      ${countermeasuresHtml(M)}</div>`+
      `<div class="card"><h3>挂载预设 · 挂点分组 / 质量 <span class="sub">来源 char/config/wpcost.blk → units/${esc(d.unit)}/weapons</span></h3>
      <div class="alert info">只列<b>实际生效</b>字段：<code>weaponmask</code>（挂点分组，决定预设能挂哪些挂点）、挂载质量（影响飞行性能）。
      经济/备弹组数已折叠，点开可改。</div>
      ${payloadHtml(d.payload)}</div>`;
    bindAmmo();
    bindHardpoints();
    bindLoadoutLimit();
    renderHardpointMap(curUnit,M.hardpoints||[]);
  };
  if(!M){
    const _uid=curUnit, _seq=_openSeq;
    $('#tabbox').innerHTML='<div class="hint">读取机炮/挂点数据中…</div>';
    api('/api/ammo/'+encodeURIComponent(_uid)).then(m=>{
      if(_seq!==_openSeq || curUnit!==_uid) return;      // B2 同源：切走了就别回填
      if(m && m.error){
        toast('机炮读取失败：'+esc(m.error));
        if(!AIR) return;
        M={name:AIR.name,unit:AIR.unit,kind:'air',weapons:[],cannons:[],hardpoints:[],wpcostKey:null};
      }else if(m && m.unit && String(m.unit)!==String(curUnit)) return;
      else M=m;
      renderBody();
    }).catch(e=>{ if(_seq!==_openSeq||curUnit!==_uid) return; toast('机炮读取失败：'+esc((e&&e.message)||e),8000,true); });
    return;
  }
  renderBody();
}

/* 飞机发动机与质量（FM blk 的 EngineN/Main + Mass）——坦克的 VehiclePhys/engine 飞机没有 */
function airEngineHtml(d){
  const box=d.engines||{}, e=box.engines||[], ms=box.mass||{};
  if(!e.length && !Object.keys(ms).length) return '';
  const F=[['power','功率 Power',null],['rpmNom','额定转速 RPMNom',null],
           ['rpmMax','最大转速 RPMMax',null],['rpmMaxAllowed','允许超转 RPMMaxAllowed',null],
           ['thrustMax0','静态推力 N（ThrustMax0）',null],['fuelFull','满油门油耗',null]];
  // P1-2：srcName 才是 FM 里真正存参数的键（类型式 = EngineType0，Engine0 只是空实例）。
  // 第三段带 srcName，collectChanges 才能把它传回后端，否则永远写 Engine0/Main（改了不生效）。
  const engRows=e.map(x=>{
    const src=x.srcName||x.name;
    const tag=(src!==x.name)?` <span class="sub">写 ${esc(src)}</span>`:'';
    return `<details class="fold" open><summary>${esc(x.name)}${tag}</summary><div class="kv">`+
      F.map(([k,cn,ti])=>`<div><label title="${esc(ti||cn)}">${esc(cn)}</label><input data-aeng="${esc(x.name)}|${k}|${esc(src)}" value="${num(x[k])}" data-orig="${num(x[k])}"></div>`).join('')+
      `</div></details>`;
  }).join('');
  const MC={EmptyMass:'空重 kg',Takeoff:'起飞重量 kg',MaxFuelMass0:'满油质量 kg',OilMass:'滑油质量 kg'};
  const massRows=Object.keys(MC).filter(f=>ms[f]!=null).map(f=>
    `<div><label>${MC[f]}</label><input data-amass="${f}" value="${num(ms[f])}" data-orig="${num(ms[f])}"></div>`).join('');
  return `<div class="card"><h3>发动机与质量 <span class="sub">来源 ${esc(d.fmBlk||('flightmodels/fm/'+(d.unit||'')+'.blk'))}</span>
    <button class="sm" onclick="airAutoTw()" title="输入目标推重比 T/W，根据选定的模式自动缩放发动机推力/功率或质量（联动结果逐项列出）">按推重比自动匹配联动</button>
    <button class="sm ghost" onclick="airAutoTune()" title="输入目标功率（和可选推力），自动按比例缩放功率曲线/推力，并把转限、过热时间、散热、起落架限速等保护量拉到上限，逐项标注">按功率自动匹配联动</button></h3>
    <div id="at_out"></div>
    <div class="hint">飞机没有被坦克那种 <code>VehiclePhys/engine</code>：发动机参数在 FM 的
      <code>Engine0 / Engine1</code>（功率 Power、转速 RPM、静态推力 ThrustMax0），质量在 <code>Mass</code>。
      改「空重 / 满油 / 起飞重量」会直接影响能否起飞与机动；推重比 / 功重比见上方联动参考。</div>
    ${engRows}
    ${massRows?`<details class="fold" open><summary>质量 Mass</summary><div class="kv">${massRows}</div></details>`:''}
    ${airEngineAdvHtml(d)}</div>`;
}

/* 按后端返回的引擎槽渲染（Engine0/Engine1…；只有 EngineType0 的机型就一条）+ 油量/油耗/空重一组 */
function airEngineAdvHtml(d){
  const box=(d&&d.engines)||{}, es=box.engines||[], ms=box.mass||{};
  const cur=v=>(v==null||v==='')?'—':num(v);
  // 同一个 EngineTypeN 被多个挂载槽引用时提醒：推力基准写的是同一个字段
  const seen={}, dups=[];
  es.forEach(e=>{ const s=String(e.srcName||e.name||''); if(!s) return;
    if(seen[s]){ if(dups.indexOf(s)<0) dups.push(s); } else seen[s]=1; });
  const slotHtml=es.map((e,i)=>{
    const nm=String(e.name||('Engine'+i)), src=String(e.srcName||e.name||nm);
    return `<div class="agrp"><div class="agrp-head"><b>${esc(nm)}</b>
      <span class="hint">写 ${esc(src)}</span><span class="sp"></span>
      <span class="hint ae-cur" data-ae-cur="slot:${i}">当前 ThrustMax0 ${cur(e.thrustMax0)} N · 功率 ${cur(e.power)} 马力</span></div>
      <div class="kv">
        <div><label title="${esc(AE_TIP.thrustmax0)}">推力基准 ThrustMax0 <span class="hint">N · 留空不改</span></label>
          <input data-ae-thrustmax0="${esc(nm+'|'+src)}" data-orig="" title="${esc(AE_TIP.thrustmax0)}"
            placeholder="留空 = 不改（当前 ${cur(e.thrustMax0)}）"></div>
        <div><label title="${esc(AE_TIP.tablemult)}">推力网格缩放 tableThrustMult <span class="hint">倍率 · 默认 1</span></label>
          <input data-ae-tablemult="${esc(nm+'|'+src)}" data-orig="" title="${esc(AE_TIP.tablemult)}"
            placeholder="留空 = 不改（例：1.05）"></div>
      </div></div>`;
  }).join('');
  const dupHtml=dups.length
    ? `<div class="hint">注意：<b>${dups.map(s=>esc(s)).join('、')}</b> 被多个引擎槽共用 —— 推力基准写的是同一个
       <code>ThrustMax0</code>，填一处会同时影响这些槽（都填以最后一个为准）。</div>`:'';
  return `<details class="fold" open><summary>发动机 / 质量 · 高级参数（推力网格 · 油量 · 油耗 · 空重）</summary>
    <div class="alert info">这一组是<b>绝对值 + 倍率</b>，全部 <b>留空 = 不改</b>；非法数字会标红并拒绝提交。
      填完点「应用本组到内存」（只写服务端内存、不装机），之后统一用顶栏 <b>「保存并安装到游戏」</b>落盘。</div>
    ${dupHtml}
    ${slotHtml}
    <div class="agrp"><div class="agrp-head"><b>油量 / 油耗 / 空重</b><span class="sp"></span>
      <span class="hint ae-cur" data-ae-cur="mass">当前 EmptyMass ${cur(ms.EmptyMass)} kg · MaxFuelMass0 ${cur(ms.MaxFuelMass0)} kg</span></div>
      <div class="kv">
        <div><label title="${esc(AE_TIP.fuelmult)}">油量倍率 fuelMult <span class="hint">倍率 · 默认 1</span></label>
          <input data-ae-fuelmult data-orig="" title="${esc(AE_TIP.fuelmult)}" placeholder="留空 = 不改（例：1.5）"></div>
        <div><label title="${esc(AE_TIP.fuelburn)}">油耗绝对值 fuelBurn <span class="hint">0~1 · 留空不改</span></label>
          <input data-ae-fuelburn data-orig="" title="${esc(AE_TIP.fuelburn)}" placeholder="留空 = 不改（例：0.001）"></div>
        <div><label title="${esc(AE_TIP.fuelburnmult)}">油耗倍率 fuelBurnMult <span class="hint">倍率 · 默认 1</span></label>
          <input data-ae-fuelburnmult data-orig="" title="${esc(AE_TIP.fuelburnmult)}" placeholder="留空 = 不改（例：0.5）"></div>
        <div><label title="${esc(AE_TIP.emptymass)}">空重 EmptyMass <span class="hint">kg · 留空不改</span></label>
          <input data-ae-emptymass data-orig="" title="${esc(AE_TIP.emptymass)}" placeholder="留空 = 不改（当前 ${cur(ms.EmptyMass)}）"></div>
        <div><label title="${esc(AE_TIP.gearspeed)}">${esc(I18N.t('ui.text.10602'))}</label>
          <input data-ae-gear data-orig="" title="${esc(AE_TIP.gearspeed)}" placeholder="${esc(I18N.t('ui.text.10603',{t1:cur(ms.GearDestructionIndSpeed)}))}"></div>
        <div><label title="${esc(AE_TIP.vne)}">${esc(I18N.t('ui.text.10660'))}</label>
          <input data-ae-vne data-orig="" title="${esc(AE_TIP.vne)}" placeholder="${esc(I18N.t('ui.text.10663'))}"></div>
        <div><label title="${esc(AE_TIP.vnemach)}">${esc(I18N.t('ui.text.10661'))}</label>
          <input data-ae-vnemach data-orig="" title="${esc(AE_TIP.vnemach)}" placeholder="${esc(I18N.t('ui.text.10663'))}"></div>
        <div><label title="${esc(AE_TIP.vnectl)}">${esc(I18N.t('ui.text.10662'))}</label>
          <input data-ae-vnectl data-orig="" title="${esc(AE_TIP.vnectl)}" placeholder="${esc(I18N.t('ui.text.10663'))}"></div>
      </div></div>
    <div class="hint">油耗两项二选一：<b>绝对值</b> fuelBurn 把 4 个 FuelConsumptionOn* 直接设成该数；
      <b>倍率</b> fuelBurnMult 在当前值上乘系数。两项都填 → 绝对值覆盖倍率结果。
      油量倍率会同步放大所有油箱容量（保证合计 = MaxFuelMass0）；只改 MaxFuelMass0 一个数，游戏会按小的那个卡油量。</div>
    <div style="margin-top:8px"><button class="sm primary" id="ae_apply" onclick="applyAirEngineAdv()"
      title="把本组「非空且已改动」的参数写入服务端内存（不装机、不写盘）；生成一条 air_engine 改动，之后点顶栏「保存并安装到游戏」才落地">
      应用本组到内存</button> <span class="hint" id="ae_state"></span></div>
  </details>`;
}

/* 读一个 data-ae-* 输入框：
 *   null     = 留空（不改）或与上次已提交值相同 → 不提交
 *   number   = 有效数字
 *   {bad:…}  = 非法 → 标红 + 记录原因（调用方决定是否整体拒交）
 */
function _aeRead(inp, rule){
  if(!inp) return null;
  const raw=String(inp.value==null?'':inp.value).trim();
  const orig=String(inp.dataset.orig==null?'':inp.dataset.orig).trim();
  if(raw==='' || raw===orig){ inp.classList.remove('ae-bad'); return null; }
  const n=Number(raw);
  let why='';
  if(!isFinite(n)) why='不是有效数字';
  else if(rule && rule.chk) why=rule.chk(n)||'';
  inp.classList.toggle('ae-bad',!!why);
  return why ? {bad:(rule?rule.label:'参数')+'「'+raw+'」'+why} : n;
}

/* 收集本组改动（只返回非空且已改动的项）。bad 列表给「应用本组到内存」按钮用：
 * 有非法项时整体拒交（toast + 标红）；collectChanges 自动落内存时静默跳过非法项。 */
function airEngineAdvCollect(){
  const out={engines:[], mass:{}, fuelMult:null, fuelBurn:null, fuelBurnMult:null, bad:[], n:0};
  const es=((AIR&&AIR.engines)||{}).engines||[];
  const pick=(attr,dsKey,key)=>($$('#tabbox input[data-ae-'+attr+']')
    .find(i=>String(i.dataset[dsKey]||'')===key)||null);
  const take=(inp,rule,onOk)=>{
    const r=_aeRead(inp,rule);
    if(r==null) return;
    if(typeof r==='object'){ out.bad.push(r.bad); return; }
    onOk(r); out.n++;
  };
  es.forEach(e=>{
    const nm=String(e.name||''), src=String(e.srcName||e.name||nm), key=nm+'|'+src;
    const rec={name:nm, srcName:src};
    let any=false;
    take(pick('thrustmax0','aeThrustmax0',key), AE_RULES.thrustmax0, v=>{ rec.thrustMax0=v; any=true; });
    take(pick('tablemult','aeTablemult',key), AE_RULES.tablemult, v=>{ rec.tableThrustMult=v; any=true; });
    if(any) out.engines.push(rec);
  });
  take($('#tabbox input[data-ae-fuelmult]'), AE_RULES.fuelmult, v=>{ out.fuelMult=v; });
  take($('#tabbox input[data-ae-fuelburn]'), AE_RULES.fuelburn, v=>{ out.fuelBurn=v; });
  take($('#tabbox input[data-ae-fuelburnmult]'), AE_RULES.fuelburnmult, v=>{ out.fuelBurnMult=v; });
  take($('#tabbox input[data-ae-emptymass]'), AE_RULES.emptymass, v=>{ out.mass.EmptyMass=v; });
  take($('#tabbox input[data-ae-gear]'), AE_RULES.gearspeed, v=>{ out.gear=v; });
  take($('#tabbox input[data-ae-vne]'), AE_RULES.vne, v=>{ out.vne=v; });
  take($('#tabbox input[data-ae-vnemach]'), AE_RULES.vnemach, v=>{ out.vneMach=v; });
  take($('#tabbox input[data-ae-vnectl]'), AE_RULES.vnectl, v=>{ out.vneControl=v; });
  return out;
}

/* 提交本组到服务端内存（POST /api/save，无 install）→ 一条 air_engine change */
async function applyAirEngineAdv(){
  if(!curUnit || !AIR){ toast('先打开一台飞机的「动力」页再填这组参数'); return; }
  const r=airEngineAdvCollect();
  if(r.bad.length){ toast('有非法值，未提交（已标红）：'+esc(r.bad.slice(0,3).join('；')),10000,true); return; }
  if(!r.n){ toast('这组参数没有改动（留空 = 不改）'); return; }
  const payload={kind:'air_engine', unit:curUnit, engines:r.engines};
  if(Object.keys(r.mass).length) payload.mass=r.mass;
  if(r.fuelMult!=null) payload.fuelMult=r.fuelMult;
  if(r.fuelBurn!=null) payload.fuelBurn=r.fuelBurn;
  if(r.fuelBurnMult!=null) payload.fuelBurnMult=r.fuelBurnMult;
  if(r.gear!=null) payload.gearSpeed=r.gear;   // 起落架限速 Mass/GearDestructionIndSpeed（km/h）
  if(r.vne!=null) payload.vne=r.vne;               // 超速解体限速 Vne（km/h）
  if(r.vneMach!=null) payload.vneMach=r.vneMach;   // 马赫解体限速 VneMach
  if(r.vneControl!=null) payload.vneControl=r.vneControl; // 受控速度上限 VneControl
  const btn=$('#ae_apply'), oldTxt=btn?btn.textContent:'';
  if(btn){ btn.disabled=true; btn.textContent='写入中…'; }
  let j=null;
  try{ j=await post('/api/save',{changes:[payload]}); }
  finally{ if(btn){ btn.disabled=false; btn.textContent=oldTxt||'应用本组到内存'; } }
  const res=((j&&j.results)||[])[0]||{};
  if(!j || !j.ok || !res.ok){
    toast('写入失败：'+esc(res.error||(j&&j.error)||'未知错误'),10000,true);
    return;
  }
  // 已进内存：把本组输入框的 data-orig 刷成刚提交的值，避免 collectChanges 再次提交同一项
  $$('#tabbox input[data-ae-thrustmax0], #tabbox input[data-ae-tablemult], #tabbox input[data-ae-fuelmult], #tabbox input[data-ae-fuelburn], #tabbox input[data-ae-fuelburnmult], #tabbox input[data-ae-emptymass]').forEach(inp=>{
    const raw=String(inp.value==null?'':inp.value).trim();
    if(raw!=='') inp.dataset.orig=raw;
    inp.classList.remove('ae-bad','changed');
  });
  appliedChanges++; updateDirtyBadge();
  try{ await refetchData(); }catch(_){}
  try{ airEngineAdvHints(); }catch(_){}
  const wrote=(Array.isArray(res.wrote)&&res.wrote.length)
    ? ('（写了 '+res.wrote.length+' 处：'+res.wrote.slice(0,3).join('、')+'）') : '';
  toast('已加入待写入（记得点保存并安装到游戏）'+esc(wrote),9000);
}

/* 刷新「当前 …」提示 + placeholder（提交成功后用，不重渲染、不冲掉别处未提交的输入） */
function airEngineAdvHints(){
  const box=(AIR&&AIR.engines)||{}, es=box.engines||[], ms=box.mass||{};
  const cur=v=>(v==null||v==='')?'—':num(v);
  $$('#tabbox .ae-cur').forEach(el=>{
    const k=String(el.dataset.aeCur||'');
    if(k==='mass') el.textContent='当前 EmptyMass '+cur(ms.EmptyMass)+' kg · MaxFuelMass0 '+cur(ms.MaxFuelMass0)+' kg';
    else if(k.indexOf('slot:')===0){
      const e=es[+k.slice(5)]||{};
      el.textContent='当前 ThrustMax0 '+cur(e.thrustMax0)+' N · 功率 '+cur(e.power)+' 马力';
    }
  });
  $$('#tabbox input[data-ae-thrustmax0]').forEach((inp,i)=>{
    const e=es[i]; if(e) inp.placeholder='留空 = 不改（当前 '+cur(e.thrustMax0)+'）';
  });
  const em=$('#tabbox input[data-ae-emptymass]');
  if(em) em.placeholder='留空 = 不改（当前 '+cur(ms.EmptyMass)+'）';
}

/* 边输入边校验（非法标红 + 状态行提示）；合法值由 bindAirPerf 的 recalc 同步到推重比参考 */
function bindAirEngineAdv(){
  const attrOf=inp=>{
    for(const k of Object.keys(inp.dataset)){
      if(k.slice(0,2)!=='ae') continue;
      const low=k.slice(2).toLowerCase();
      if(AE_RULES[low]) return low;
    }
    return '';
  };
  $$('#tabbox input[data-ae-thrustmax0], #tabbox input[data-ae-tablemult], #tabbox input[data-ae-fuelmult], #tabbox input[data-ae-fuelburn], #tabbox input[data-ae-fuelburnmult], #tabbox input[data-ae-emptymass]')
    .forEach(inp=>{
      inp.addEventListener('input',()=>{
        const raw=String(inp.value==null?'':inp.value).trim();
        const st=$('#ae_state');
        if(raw===''){ inp.classList.remove('ae-bad'); if(st) st.textContent=''; return; }
        const n=Number(raw), rule=AE_RULES[attrOf(inp)];
        const why=(!isFinite(n))?'不是有效数字':((rule&&rule.chk)?rule.chk(n):'');
        inp.classList.toggle('ae-bad',!!why);
        if(st) st.textContent = why ? ('⚠ '+(rule?rule.label:'参数')+'：'+why) : '';
      });
    });
}

/* 建议 1：按推重比自动匹配联动（与 air_tw change 对应）
 * 三种模式：engine=只调发动机（推力/功率同比例）/ mass=只调质量 / both=各走一半。 */
function airAutoTw(){
  const d=AIR||{}, g=d.engines||{}, perf=d.perf||{};
  if(!(g.engines||[]).length){ toast('这台载具没有可调的飞机发动机'); return; }
  const curTw=perf.tw, curMass=perf.massTakeoff, curThr=perf.thrustTotal;
  if(curTw==null){ toast('这台飞机没有静态推力字段（ThrustMax0），无法按推重比联动；请用「按功率自动匹配联动」',9000); return; }
  if(perf.twTrustworthy===false){ toast('该机静态推力只是个象征值（算出来 T/W='+num(curTw)+'），不能当推重比用；请用「按功率自动匹配联动」',10000); return; }
  $('#dlg').innerHTML=`<h3>按推重比自动匹配联动</h3>
    <div class="hint">目标推重比 T/W = 静态推力合计（kgf）÷ 起飞质量（kg）。
      三种模式的差别：<b>只调发动机</b> = 推力/功率按比例放大、质量不动；
      <b>只调质量</b> = 发动机不动、把空重/满油/起飞重量按比例缩放；
      <b>两边各走一半</b> = 推力 ×√k、质量 ÷√k（推重比同样达标，机动/起降手感折中）。</div>
    <div class="kv">
      <div><label>当前推重比</label><div class="mono">${num(curTw)}</div></div>
      <div><label>当前起飞质量</label><div class="mono">${curMass==null?'—':num(curMass)+' kg'}</div></div>
      <div><label>当前静态推力</label><div class="mono">${curThr==null?'—':num(curThr)+' kgf'}</div></div>
      <div><label>目标推重比</label><input id="atw_ratio" value="${num(curTw)}"></div>
      <div><label>模式</label><select id="atw_mode">
        <option value="both" selected>两边各走一半（推荐）</option>
        <option value="engine">只调发动机（推力/功率）</option>
        <option value="mass">只调质量</option>
      </select></div>
    </div>
    <div style="margin-top:10px"><h4 style="margin:0 0 6px">联动预览</h4><div id="atw_prev" class="hint">填目标推重比后点「预览」看逐项改动</div></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="ghost" id="atw_prevbtn">预览</button>
      <button class="primary" id="atw_go">执行并标注</button></div>`;
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide');
  $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  // 预览 = 与服务端同一套公式（不写盘），让用户先看清会改成什么
  const preview=(target)=>{
    const k0=target/curTw;
    const mode=$('#atw_mode').value;
    let kt=1, km=1;
    if(mode==='engine') kt=k0;
    else if(mode==='mass') km=1/k0;
    else { const r=Math.sqrt(k0); kt=r; km=1/r; }
    const tw=curTw*kt/km, m=(curMass==null?null:curMass*km), t=(curThr==null?null:curThr*kt);
    return {kt,km,tw,m,t};
  };
  const showPrev=()=>{
    const target=parseFloat($('#atw_ratio').value);
    if(!(target>0)){ toast('目标推重比必须大于 0'); return; }
    const r=preview(target);
    const okR=(r.kt>=0.05&&r.kt<=20&&r.km>=0.05&&r.km<=20);
    $('#atw_prev').innerHTML=`<table style="width:100%"><tbody>
      <tr><td>推力系数 / 质量系数</td><td><b>×${r.kt.toFixed(4)}</b> / <b>×${r.km.toFixed(4)}</b></td></tr>
      <tr><td>推重比</td><td>${num(curTw)} → <b>${num(r.tw)}</b></td></tr>
      <tr><td>起飞质量</td><td>${curMass==null?'—':num(curMass)} → <b>${r.m==null?'—':num(r.m)} kg</b></td></tr>
      <tr><td>静态推力合计</td><td>${curThr==null?'—':num(curThr)} → <b>${r.t==null?'—':num(r.t)+' kgf'}</b></td></tr>
      ${okR?'':'<tr><td colspan="2" class="tag bad">比例超出安全范围（0.05~20），服务端会拒绝</td></tr>'}
      </tbody></table>`;
  };
  $('#atw_prevbtn').onclick=showPrev;
  $('#atw_go').onclick=async()=>{
    const target=parseFloat($('#atw_ratio').value);
    if(!(target>0)){ toast('目标推重比必须大于 0'); return; }
    await flushPendingEdits();        // 先把本页输入框里的改动写进内存，避免被联动覆盖
    const mode=$('#atw_mode').value;
    const j=await post('/api/save',{changes:[{kind:'air_tw',unit:curUnit,ratio:target,mode}]});
    const r=(j.results||[])[0]||{};
    if(!j.ok||!r.ok){ toast('失败：'+esc(r.error||j.error||''),9000); return; }
    appliedChanges++;
    const rows=r.rows||[];
    $('#atw_prev').innerHTML=(r.summary?`<div class="alert ok">推重比 ${r.summary.twBefore} → <b>${r.summary.twAfter}</b>
      · 起飞质量 ${r.summary.massBefore} → <b>${r.summary.massAfter}</b> kg
      · 静态推力 ${r.summary.thrustBefore} → <b>${r.summary.thrustAfter}</b> kgf</div>`:'')+
      '<table style="width:100%"><thead><tr><th>字段</th><th>原值</th><th>新值</th><th>说明</th></tr></thead><tbody>'+
      rows.map(x=>`<tr><td class="mono">${esc(x.field)}</td><td>${x.before==null?'—':num(x.before)}</td><td><b>${x.after==null?'—':num(x.after)}</b></td><td class="hint">${esc(x.note||'')}</td></tr>`).join('')+
      '</tbody></table>';
    toast(`已按推重比联动 ${rows.length} 项，记得「保存并安装」`,8000);
    AIR=null; renderAirPower();       // 重新拉一次（服务端内存里已是新值）
  };
}

/* 按目标功率自动匹配联动数据（功率曲线/推力按比例缩放；保护类上限拉满），结果逐项标注 */
function airAutoTune(){
  const g=(AIR&&AIR.engines)||{}, e=g.engines||[], ms=g.mass||{};
  if(!e.length){ toast('这台载具没有可调的飞机发动机'); return; }
  const basePower=e[0].power||0, baseThrust=e[0].thrustMax0||0;
  $('#dlg').innerHTML=`<h3>按功率自动匹配联动数据</h3>
    <div class="hint">自变量是<b>功率</b>（可选填推力）。工具会按比例缩放 Compressor 功率曲线与推力，并把转限/过热时间/散热/起落架限速等<b>上限类</b>拉到允许上限，改完逐项列出。</div>
    <div class="kv">
      <div><label>目标最大功率（马力）</label><input id="at_p" value="${basePower||1600}"><span class="hint">当前 ${basePower||'—'}</span></div>
      <div><label>目标静态推力（N，可留空）</label><input id="at_t" placeholder="留空 = 按功率比例同步"><span class="hint">当前 ${baseThrust||'—'}</span></div>
    </div>
    <div id="at_res" style="max-height:34vh;overflow:auto;margin-top:8px"></div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="at_go">执行并标注</button></div>`;
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  $('#at_go').onclick=async()=>{
    const p=parseFloat($('#at_p').value), t=parseFloat($('#at_t').value);
    if(!(p>0)){ toast('功率必须大于 0'); return; }
    const j=await post('/api/save',{changes:[{kind:'air_autotune',unit:curUnit,
      power:p,thrust:(t>0?t:null)}]});
    const r=(j.results||[])[0]||{};
    if(!j.ok||!r.ok){ toast('失败：'+esc(r.error||''),8000); return; }
    appliedChanges++;
    const rows=r.rows||[];
    $('#at_res').innerHTML='<table style="width:100%"><thead><tr><th>字段</th><th>原值</th><th>新值</th><th>说明</th></tr></thead><tbody>'+
      rows.map(x=>`<tr><td class="mono">${esc(x.field)}</td><td>${x.before==null?'—':num(x.before)}</td><td><b>${x.after==null?'—':num(x.after)}</b></td><td class="hint">${esc(x.note||'')}</td></tr>`).join('')+
      '</tbody></table>';
    toast(`已联动调整 ${rows.length} 项，记得「应用改动 → 保存并安装」`,7000);
  };
}

function airSimpleHtml(){
  const s=AIR_SIMPLE_PRESETS.normal;
  return `<div class="card" id="airSimpleCard"><h3>${esc(I18N.t('ui.text.10888'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.10889'))}</div>
    <div id="as_preview" class="hint">${esc(I18N.t('ui.text.10896'))}</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin:8px 0">
      <div><label>${esc(I18N.t('ui.text.10890'))} <b id="as_v_m">100</b>%</label>
        <input type="range" id="as_maneuver" min="0" max="200" step="5" value="100" style="width:100%"></div>
      <div><label>${esc(I18N.t('ui.text.10891'))} <b id="as_v_s">100</b>%</label>
        <input type="range" id="as_stability" min="0" max="200" step="5" value="100" style="width:100%"></div>
      <div><label>${esc(I18N.t('ui.text.10892'))} <b id="as_v_sp">1.00</b>×</label>
        <input type="range" id="as_speed" min="0.3" max="3" step="0.05" value="1" style="width:100%"></div>
      <div><label>${esc(I18N.t('ui.text.10893'))} <b id="as_v_st">1.00</b>×</label>
        <input type="range" id="as_strength" min="0.1" max="10" step="0.1" value="1" style="width:100%"></div>
    </div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0">
      <button class="sm" data-as-preset="safe">${esc(I18N.t('ui.text.10897'))}</button>
      <button class="sm" data-as-preset="normal">${esc(I18N.t('ui.text.10898'))}</button>
      <button class="sm" data-as-preset="激进">${esc(I18N.t('ui.text.10899'))}</button>
      <button class="sm primary" id="as_apply">${esc(I18N.t('ui.text.10894'))}</button>
    </div>
    <table><thead><tr><th>${esc(I18N.t('ui.text.10895'))}</th><th>old</th><th>new</th><th>clamp</th></tr></thead>
      <tbody id="as_rows"></tbody></table>
  </div>`;
}

function bindAirSimple(){
  const g=id=>document.getElementById(id);
  if(!g('as_maneuver')) return;
  const read=()=>({maneuver:+g('as_maneuver').value, stability:+g('as_stability').value,
                   speed:+g('as_speed').value, strength:+g('as_strength').value});
  let t=null;
  const render=async()=>{
    const p=read();
    g('as_v_m').textContent=p.maneuver; g('as_v_s').textContent=p.stability;
    g('as_v_sp').textContent=p.speed.toFixed(2); g('as_v_st').textContent=p.strength.toFixed(2);
    try{
      const q=new URLSearchParams({maneuver:p.maneuver,stability:p.stability,speed:p.speed,strength:p.strength});
      const j=await api('/api/air-simple/'+encodeURIComponent(curUnit)+'?'+q.toString());
      const rows=(j.wrote||[]).slice(0,80).map(x=>
        `<tr><td class="mono">${esc(x.field)}</td><td>${esc(String(x.old))}</td><td>${esc(String(x.new))}</td><td>${x.clamped?'✔':''}</td></tr>`).join('');
      g('as_rows').innerHTML=rows;
      g('as_preview').textContent=I18N.t('ui.text.10896')+' · '+(j.counts?j.counts.wrote:0);
    }catch(e){ g('as_preview').textContent=String(e.message||e); }
  };
  ['as_maneuver','as_stability','as_speed','as_strength'].forEach(id=>{
    const el=g(id); if(el) el.oninput=()=>{ clearTimeout(t); t=setTimeout(render,220); };
  });
  $$('#airSimpleCard [data-as-preset]').forEach(b=>{
    b.onclick=()=>{ const p=AIR_SIMPLE_PRESETS[b.dataset.asPreset]; if(!p) return;
      g('as_maneuver').value=p.maneuver; g('as_stability').value=p.stability;
      g('as_speed').value=p.speed; g('as_strength').value=p.strength; render(); };
  });
  const ap=g('as_apply');
  if(ap) ap.onclick=async()=>{
    ap.disabled=true;
    try{
      const p=read();
      const r=await api('/api/save',{method:'POST',body:{changes:[{kind:'air_simple',unit:curUnit,params:p}]}});
      if(r&&r.ok){ toast((I18N.t('ui.text.10894'))+' ✓ '+((r.results&&r.results[0]&&r.results[0].counts&&r.results[0].counts.wrote)||0)); appliedChanges++; await flushPendingEdits(); await refetchData(); }
      else toast((r&&r.error)||'失败');
    }catch(e){ toast(String(e.message||e)); }
    ap.disabled=false;
  };
  render();
}

function renderAirAero(){
  if(!loadAirThen(renderAirAero)) return;
  const d=AIR;
  const aero=d.aero||{};
  const body=airAeroHtml();
  const _simple=(AIR_AERO_MODE==='simple');
  const modeBar=`<div class="card"><h3>${esc(I18N.t('ui.text.10886'))}</h3>
    <div style="display:flex;gap:8px;margin:6px 0">
      <button class="sm ${_simple?'primary':''}" id="aeroModeSimple">${esc(I18N.t('ui.text.10887'))}</button>
      <button class="sm ${_simple?'':'primary'}" id="aeroModeDetail">${esc(I18N.t('ui.text.10888'))}</button>
    </div></div>`;
  $('#tabbox').innerHTML=airHeadHtml(d)+modeBar+(_simple?airSimpleHtml():`<div class="card"><h3>气动区 · 安定面/舵面系数 ${airAeroDialectHtml(aero)}</h3>
    <div class="alert info">本页<b>只放气动数据</b>。发动机（功率/推力/转速/油耗）与质量（空重/满油/起飞重量）
      已统一归到 <b>「动力」页签</b>（问题 9：以前直升机在「气动」里调引擎，归组不合理）。</div>
    <div class="hint">来源 <code>${esc(d.fmBlk)}</code>；每项带原值，改了会标黄。气动面坐标（Arm）是三个数的向量，按
      <code>x, y, z</code> 用逗号分隔填。<br>
      <b>微调</b>：数值框下方 <b>− / +</b> 按钮按 <b>0.01% / 0.1% / 1%</b> 百分比步长增减（当前值 ×(1±步长)），
      旁边会显示 <b>原值 → 新值 (变化%)</b>，不用再手算该改多少。</div>
    ${body?`<details class="fold" open><summary>展开气动系数（舵面 · 安定面 · 面积 · 焦点 · 机身）</summary>
    ${body}
    </details>`
    :`<div class="alert">该机的气动文件里没有可识别的气动字段（既没有顶层 Areas/Focus，也没有
        Aerodynamics/WingPlane）。<br>气动文件：<code>${esc(d.fmBlk||'—')}</code>
        ${aero.dialect?` · 识别结果：<code>${esc(String(aero.dialect))}</code>`:''}</div>`}
  </div>`);
  bindAirInputs();
  const ms=document.getElementById('aeroModeSimple'), md=document.getElementById('aeroModeDetail');
  if(ms) ms.onclick=()=>{ AIR_AERO_MODE='simple'; localStorage.setItem('wt_air_aero_mode','simple'); renderAirAero(); };
  if(md) md.onclick=()=>{ AIR_AERO_MODE='detail'; localStorage.setItem('wt_air_aero_mode','detail'); renderAirAero(); };
  bindAirSimple();
}

/* ===== 动力页（问题 9 + 建议 1）：发动机 / 质量 / 推重比联动 =====
 * 飞机与直升机的引擎参数都在 FM blk 的 EngineN/Main（功率、转速、静态推力 ThrustMax0）
 * 和 Mass（空重/满油/起飞重量）。以前放在「气动」页，和「动力」这个大块对不上；
 * 现在统一放这里，气动页只留气动系数。 */
function airPerfHtml(d){
  const p=d.perf||{};
  const f=v=>(v==null||v==='')?'—':num(v);
  return `<div class="card"><h3>发动机与质量 · 联动参考 <span class="sub">数据源 ${esc(d.fmBlk||'')}</span></h3>
    <div class="alert info">推重比 T/W = 各发动机<b>静态推力合计</b>（<code>Main/ThrustMax/ThrustMax0</code>，单位 <b>kgf</b>）
      ÷（起飞质量 kg）；功重比 = 功率合计（马力）÷ 起飞质量（吨）。
      <b>改下面任何一项，这里的数会实时重算</b>；点「按推重比自动匹配联动」可按目标推重比一次性调好。</div>
    <div class="kv">
      <div><label>发动机台数</label><div class="mono" id="pf_cnt">${esc(p.engineCount||0)}</div></div>
      <div><label>功率合计</label><div class="mono" id="pf_pw">${f(p.powerTotal)} 马力</div></div>
      <div><label>静态推力合计</label><div class="mono" id="pf_thr">${f(p.thrustTotal)} kgf</div></div>
      <div><label>起飞质量</label><div class="mono" id="pf_m">${f(p.massTakeoff)} kg</div></div>
      <div><label>推重比 T/W</label><div class="mono" id="pf_tw">${p.tw==null?'—':(p.twTrustworthy===false?num(p.tw)+'（推力字段不可用，仅供参考）':num(p.tw))}</div></div>
      <div><label>功重比 hp/t</label><div class="mono" id="pf_pwt">${p.pw==null?'—':num(p.pw)}</div></div>
    </div>
    <div class="hint">${esc(p.note||'')}</div></div>`;
}

/* 按当前输入框里的值实时重算推重比 / 功重比（不写盘，只是预览） */
function bindAirPerf(){
  const box=AIR&&AIR.engines; if(!box) return;
  const recalc=()=>{
    let power=0, thrust=0;
    // 高级参数组的「推力基准 ThrustMax0」按槽覆盖同槽 data-aeng 的 thrustMax0（以它为准）
    const aeThr={};
    $$('#tabbox input[data-ae-thrustmax0]').forEach(inp=>{
      const nm=String(inp.dataset.aeThrustmax0||'').split('|')[0];
      const x=parseFloat(inp.value);
      if(nm && isFinite(x) && x>0) aeThr[nm]=x;
    });
    $$('#tabbox input[data-aeng]').forEach(inp=>{
      const parts=String(inp.dataset.aeng).split('|');
      const nm=parts[0], f=parts[1];
      const x=parseFloat(inp.value);
      if(!isFinite(x)) return;
      if(f==='power') power+=x;
      if(f==='thrustMax0') thrust+=(aeThr[nm]!=null?aeThr[nm]:x);
    });
    let mass=0;
    const take=$('#tabbox input[data-amass="Takeoff"]');
    const empty=$('#tabbox input[data-amass="EmptyMass"]');
    const fuel=$('#tabbox input[data-amass="MaxFuelMass0"]');
    const aeEmptyInp=$('#tabbox input[data-ae-emptymass]');
    const aeEmpty=aeEmptyInp?parseFloat(aeEmptyInp.value):NaN;
    const nv=e=>e&&isFinite(parseFloat(e.value))?parseFloat(e.value):0;
    const emptyV=(isFinite(aeEmpty)&&aeEmpty>0)?aeEmpty:nv(empty);   // 高级参数组的空重优先
    mass=nv(take)||(emptyV+nv(fuel));
    const set=(id,txt)=>{const e=$('#'+id); if(e) e.textContent=txt;};
    set('pf_pw',(power?num(power):'—')+' 马力');
    set('pf_thr',(thrust?num(thrust):'—')+' kgf');
    set('pf_m',(mass?num(mass):'—')+' kg');
    set('pf_tw',(mass>0&&thrust>0)?(num(thrust/mass)+((AIR&&AIR.perf&&AIR.perf.twTrustworthy===false)?'（推力字段不可用，仅供参考）':'')):'—');   // ThrustMax0 单位 kgf → T/W = kgf/kg
    set('pf_pwt',(mass>0&&power>0)?num(power/(mass/1000)):'—');
  };
  $$('#tabbox input[data-aeng], #tabbox input[data-amass], #tabbox input[data-ae-thrustmax0], #tabbox input[data-ae-emptymass], #tabbox input[data-ae-gear], #tabbox input[data-ae-vne], #tabbox input[data-ae-vnemach], #tabbox input[data-ae-vnectl]').forEach(inp=>inp.addEventListener('input',recalc));
  recalc();
}

function renderAirPower(){
  if(!loadAirThen(renderAirPower)) return;
  const d=AIR;
  $('#tabbox').innerHTML=airHeadHtml(d)+airPerfHtml(d)+airEngineHtml(d)+airFuelHtml(d);
  bindAirInputs();
  bindAirPerf();
  bindAirEngineAdv();      // 高级参数组（推力基准/网格缩放/油量/油耗/空重）：留空不改 + 非法标红
}
