import { hardpointsHtml, renderHardpointMap, bindHardpoints } from '/js/pages/air-hardpoints.js';
import { airEngineHtml, bindAirEngineAdv } from '/js/pages/air-engine.js';

export /* ============================================================================
 * WT 改模工具 · 飞机页（B4 逐页迁移，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用页面渲染函数，
 *   所以页面函数必须保持经典脚本语义：顶层 function 声明天然进 window，
 *   全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03（在已有 pages/* 之后）：
 *   <script src="/js/pages/air.js?v=3.9.7"></script>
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

export function airAeroRow(bucket,key){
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

export /* 气动的两套方言（后端 air_aero_info 自动识别）：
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

export /* 当前气动格式标签（让玩家知道自己在改哪套方言） */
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

export function airFuelHtml(d){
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

export function airGroupsHtml(groups){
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

export function payRow(p){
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

export function payloadHtml(presets){
  if(!presets||!presets.length) return '<div class="hint">wpcost 里没有挂载预设（该机无外部挂载）。</div>';
  const order=presets.slice().sort((a,b)=>{
    const r=x=>x.isWeaponForCustomSlot?2:(Object.keys(x.sum_weapons||{}).length?1:0);
    return r(a)-r(b)||a.name.localeCompare(b.name);
  });
  return order.map(payRow).join('');
}

export function skinMatHtml(d){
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

export function matEqText(mat){
  // 等效/防护只在**材质级**存在（armorclasses.blk，全局）；部件节点本身没有等效字段。
  if(!mat) return '';
  if(mat.kind==='composite') return Object.entries(mat.mix||{}).map(([k,v])=>k+' '+v).join(' + ');
  const bits=[];
  if(mat.armorThickness!=null) bits.push(I18N.t('ui.text.10636',{t1:num(mat.armorThickness)}));
  if(mat.armorThrough!=null) bits.push(I18N.t('ui.text.10637',{t1:num(mat.armorThrough)}));
  if(mat.armorQuality!=null) bits.push(I18N.t('ui.text.10638',{t1:num(mat.armorQuality)}));
  return bits.join(' · ');
}

export function airSkinPartsHtml(groups){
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

export function airHeadHtml(d){
  // 只出「飞机名 + unit」标题。原来这里硬编码了「装甲是材质类」的说明，
  // 而本函数被挂载页 / 弹药页 / 动力页共用 → 那几页顶部都挂着一块装甲说明（用户反馈「多余的说明框」）。
  // 装甲说明现在只放在 renderAirArmor 的装甲卡片里。
  return `<div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)}</span></h3></div>`;
}

export /* 飞机三个页签共用的懒加载：AIR 没读到就先取一次再重画 */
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

export function renderAirArmor(){
  if(!loadAirThen(renderAirArmor)) return;
  const d=AIR;
/* fix309（只读阶段）：DamageEffects 受击强制切断规则展示（cut / 跨部件）。
 * 只读；写入/快捷操作在后续阶段开放。 */
function deFmtNum(v){ const n=Number(v); return isFinite(n)?String(Math.round(n*1000)/1000):String(v==null?'':v); }
function deFxBlockHtml(name, cn, fx, forcedBy){
  fx=fx||{}; forcedBy=forcedBy||[];
  const selfRows=[];
  ['onHit','onKill'].forEach(md=>{
    (fx[md]||[]).forEach(r=>{
      const tg=Object.entries(r.targets||{}).map(([k,v])=>`${esc(k)}=${esc(deFmtNum(v))}`).join(' ');
      const oth=Object.entries(r.others||{}).map(([k,v])=>`${k}=${typeof v==='number'?deFmtNum(v):String(v)}`).join(' ');
      selfRows.push(`<tr><td>${esc(md)}</td>
        <td>${r.damage==null?esc(I18N.t('ui.text.11122')):esc(deFmtNum(r.damage))}${r.damageType?` <span class="hint">${esc(String(r.damageType))}</span>`:''}</td>
        <td>${r.cut==null?'—':esc(deFmtNum(r.cut))}</td>
        <td>${tg||'—'}</td>
        <td class="hint">${esc(oth||'—')}</td></tr>`);
    });
  });
  const selfTbl=selfRows.length
    ? `<table><thead><tr><th>${esc(I18N.t('ui.text.11117'))}</th><th>${esc(I18N.t('ui.text.11118'))}</th><th>${esc(I18N.t('ui.text.11119'))}</th><th>${esc(I18N.t('ui.text.11120'))}</th><th>${esc(I18N.t('ui.text.11121'))}</th></tr></thead><tbody>${selfRows.join('')}</tbody></table>`
    : `<div class="hint">${esc(I18N.t('ui.text.11124'))}</div>`;
  const inRows=forcedBy.map(fb=>`<tr><td class="mono">${esc(fb.part)}</td>
      <td>${esc(fb.md)}</td>
      <td>${fb.damage==null?esc(I18N.t('ui.text.11123')):esc(deFmtNum(fb.damage))}${fb.damageType?` <span class="hint">${esc(String(fb.damageType))}</span>`:''}</td>
      <td>${esc(name)}=${esc(deFmtNum(fb.value))}</td></tr>`).join('');
  const inTbl=inRows
    ? `<div class="hint" style="margin:6px 0 2px">${esc(I18N.t('ui.text.11116'))}</div>
       <table><thead><tr><th>${esc(I18N.t('ui.text.11127'))}</th><th>${esc(I18N.t('ui.text.11117'))}</th><th>${esc(I18N.t('ui.text.11118'))}</th><th>${esc(I18N.t('ui.text.11120'))}</th></tr></thead><tbody>${inRows}</tbody></table>`
    : '';
  return `<div class="de-fx" data-de-fx="${esc(name)}" style="margin:6px 0 10px;padding:6px 8px;border:1px solid var(--line);border-radius:8px">
    <div><b>${esc(cn||name)}</b> <span class="mono">${esc(name)}</span></div>
    <div style="margin-top:4px"><span class="tag">${esc(I18N.t('ui.text.11115'))}</span></div>
    ${selfTbl}${inTbl}</div>`;
}
function damageEffectsAllHtml(groups){
  const seen=new Set(); const blocks=[];
  (groups||[]).forEach(g=>(g.parts||[]).forEach(p=>{
    if(seen.has(p.name)) return;
    const fx=p.effects||{}, fb=p.forcedBy||[];
    const hasSelf=['onHit','onKill'].some(m=>(fx[m]||[]).length);
    if(!hasSelf && !fb.length) return;
    seen.add(p.name);
    blocks.push(deFxBlockHtml(p.name, p.cn||airCn(p.name), fx, fb));
  }));
  return blocks.length?blocks.join(''):`<div class="hint">${esc(I18N.t('ui.text.11124'))}</div>`;
}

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
  <div class="card" id="airDmgFxCard"><h3>${esc(I18N.t('ui.text.11113'))}</h3>
    <div class="alert info">${esc(I18N.t('ui.text.11114'))}</div>
    <details class="fold"><summary>${esc(I18N.t('ui.text.11126',{t1:((d.armor&&d.armor.damageEffects)||{}).partCount||0,t2:((d.armor&&d.armor.damageEffects)||{}).count||0}))}</summary>
      ${damageEffectsAllHtml(d.armor.groups||[])}
    </details>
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

export async function reloadAirPayload(){
  AMMO_CAT=null;           // 挂载/删除会改 wpcost 挂载账本 → 弹药目录里的「已挂载」状态要重拉
  RACK_LIB=null;           // 新建/改挂架会改容器清单 → 「加挂架」列表必须重拉，否则看不到新挂架
  const m=await api('/api/ammo/'+encodeURIComponent(curUnit));
  if(!m.error){M=m;renderTab()}
}

export function cmKindOf(name){
  return String(name||'').toLowerCase().includes('large')?'大口径干扰弹':'干扰弹';
}

export function countermeasureHtml(c){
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

export function countermeasuresHtml(m){
  const cms=(m&&m.countermeasures)||[];
  if(!cms.length) return '<div class="hint">该机没有干扰物发射器（countermeasure_*.blk）。</div>';
  const order=cms.slice().sort((a,b)=>{
    const ka=cmKindOf(a.name)==='大口径干扰弹'?1:0;
    const kb=cmKindOf(b.name)==='大口径干扰弹'?1:0;
    return ka-kb||a.name.localeCompare(b.name);
  });
  return order.map(countermeasureHtml).join('');
}

export function renderAirPayload(){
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

export function airSimpleHtml(){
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

export function bindAirSimple(){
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

export function renderAirAero(){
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

export /* ===== 动力页（问题 9 + 建议 1）：发动机 / 质量 / 推重比联动 =====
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

export /* 按当前输入框里的值实时重算推重比 / 功重比（不写盘，只是预览） */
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

export function renderAirPower(){
  if(!loadAirThen(renderAirPower)) return;
  const d=AIR;
  $('#tabbox').innerHTML=airHeadHtml(d)+airPerfHtml(d)+airEngineHtml(d)+airFuelHtml(d);
  bindAirInputs();
  bindAirPerf();
  bindAirEngineAdv();      // 高级参数组（推力基准/网格缩放/油量/油耗/空重）：留空不改 + 非法标红
}

export /* ===== 自 /js/legacy/03-app-main.js 迁入（F2：消除页面间直接引用）===== */

/* ---- 最大挂载重量（机体 blk WeaponSlots/maxloadMass；游戏内「超重」校验用的就是它） ---- */
function loadoutLimitHtml(d){
  const L=(d&&d.loadoutLimits)||{};
  if(!L || !Object.keys(L).length) return '';
  const fld=(k,label)=> L[k]!=null
    ? `<div><label title="${esc(I18N.t('ui.text.10927'))}">${esc(label)} <span class="hint">(kg)</span></label>
        <input data-ll="${k}" value="${num(L[k])}" data-orig="${num(L[k])}"></div>` : '';
  return `<div class="card"><h3>${esc(I18N.t('ui.text.10926'))} <span class="sub">${esc('WeaponSlots/maxloadMass（机体 blk）')}</span>
    <span class="sp"></span><button class="sm primary" data-ll-apply>${esc(I18N.t('ui.text.10933'))}</button></h3>
    <div class="alert info">${esc(I18N.t('ui.text.10927'))}</div>
    <div class="kv">
      ${fld('maxloadMass', I18N.t('ui.text.10930'))}
      ${fld('maxloadMassLeftConsoles', I18N.t('ui.text.10931'))}
      ${fld('maxloadMassRightConsoles', I18N.t('ui.text.10932'))}
    </div>
    <div class="hint">当前上限：总 ${L.maxloadMass!=null?num(L.maxloadMass):'—'} kg
      ${L.maxloadMassLeftConsoles!=null?' · 左侧 '+num(L.maxloadMassLeftConsoles)+' kg':''}
      ${L.maxloadMassRightConsoles!=null?' · 右侧 '+num(L.maxloadMassRightConsoles)+' kg':''}</div></div>`;
}

export function bindLoadoutLimit(){
  const btn=document.querySelector('#tabbox [data-ll-apply]');
  if(!btn) return;
  btn.onclick=async()=>{
    const ch={kind:'loadout_limit', unit:curUnit};
    let any=false;
    document.querySelectorAll('#tabbox input[data-ll]').forEach(inp=>{
      if(inp.value.trim()==='' || inp.value===inp.dataset.orig) return;
      ch[inp.dataset.ll]=inp.value; any=true;
    });
    if(!any){ toast(I18N.t('ui.text.10935')); return; }
    btn.disabled=true;
    try{
      const j=await post('/api/save',{changes:[ch]});
      if(j && j.ok){
        bumpDirtyNow();
        toast(I18N.t('ui.text.10934',{t1:(j.results&&j.results[0]&&j.results[0].wrote||[]).join(' · ')}));
        document.querySelectorAll('#tabbox input[data-ll]').forEach(inp=>{
          if(inp.value.trim()!=='') inp.dataset.orig=inp.value;
        });
      }else{
        const bad=((j&&j.results)||[]).filter(r=>!r.ok).map(r=>r.error).join('；');
        toast('写入失败：'+esc((j&&j.error)||bad||'未知错误'),8000);
      }
    }finally{ btn.disabled=false; }
  };
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.airCn = airCn;
window.airAeroRow = airAeroRow;
window.airAeroHtml = airAeroHtml;
window.airAeroDialectHtml = airAeroDialectHtml;
window.airFuelHtml = airFuelHtml;
window.airGroupsHtml = airGroupsHtml;
window.payRow = payRow;
window.payloadHtml = payloadHtml;
window.skinMatHtml = skinMatHtml;
window.matEqText = matEqText;
window.airSkinPartsHtml = airSkinPartsHtml;
window.airHeadHtml = airHeadHtml;
window.loadAirThen = loadAirThen;
window.renderAirArmor = renderAirArmor;
window.reloadAirPayload = reloadAirPayload;
window.cmKindOf = cmKindOf;
window.countermeasureHtml = countermeasureHtml;
window.countermeasuresHtml = countermeasuresHtml;
window.renderAirPayload = renderAirPayload;
window.airSimpleHtml = airSimpleHtml;
window.bindAirSimple = bindAirSimple;
window.renderAirAero = renderAirAero;
window.airPerfHtml = airPerfHtml;
window.bindAirPerf = bindAirPerf;
window.renderAirPower = renderAirPower;
window.loadoutLimitHtml = loadoutLimitHtml;
window.bindLoadoutLimit = bindLoadoutLimit;
