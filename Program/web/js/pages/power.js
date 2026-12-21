export /* ============================================================================
 * WT 改模工具 · 动力页（B4 逐页迁移，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用页面渲染函数，
 *   所以页面函数必须保持经典脚本语义：顶层 function 声明天然进 window，
 *   全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03（在已有 pages/* 之后）：
 *   <script src="/js/pages/power.js?v=3.9.9"></script>
 * 维护：本文件只做逐字符搬运，**不要在这里顺手重构**；改逻辑请另开提交。
 *      迁回/回滚：python B4-migrate.py restore power（team/work/wtmodtool/refactor2）。
 * ========================================================================== */

/* 以下函数自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ==================================================================== 动力（坦克「动力」/ 飞机「气动」里都复用这一块） */
function powerFieldsHtml(d){
  const air=d.kind==='air';
  const tr=(d&&d.transmission)||{};
  return `<div class="card"><h3>${esc(d.name)} <span class="sub">${esc(d.unit)}</span></h3>
    ${air?`<div class="alert"><b>飞机引擎单位是牛顿</b>：5000 kgf = 49000 N；
      <code>ThrustMax</code> 是<b>按高度/速度的表</b>，不能换成标量；
      <code>Mode0..4/ThrustMult</code> 会乘到实际输出上，改了 <code>Thrust</code> 要把倍率设成 1.0。</div>`
     :`<div class="alert info">坦克马力写在 <code>VehiclePhys/engine/horsePowers</code>（实测生效）。
       游戏里显示的马力 = horsePowers × ${HP_FACTOR}；下面的输入框填<b>想看到的显示马力</b>，工具自动反算 horsePowers。
       炮塔转速填的是<b>白板转速</b>（= <code>commonWeapons/Weapon/speedYaw|speedPitch</code>，1:1 直接对应）。
       <b>王牌转速会自动变慢</b>：方向机 ≈ 白板 ×0.85(mulSpeedYaw) ×0.6(gunnerSpeedDeflection) ≈ ×0.51；高低机 ≈ 白板 ×0.8(mulSpeedPitch)，再乘乘员技能（≈×0.9）。要王牌更快，就<b>把白板值再填大</b>。</div>`}
    <div style="margin:var(--sp-4) 0 var(--sp-2);display:flex;gap:var(--sp-4);align-items:center;flex-wrap:wrap"><b style="color:var(--acc)">${esc(I18N.t('ui.text.11206'))}</b><span class="hint">马力 / 转速 / 炮塔转速 / 总弹量</span><button type="button" class="sm ghost" data-glossary-open="power">${esc(I18N.t('ui.text.11177'))}</button></div>
    <div class="kv">
      <div><label>马力（游戏显示值）★</label><input id="pw_hp" value="${hpShow(d.engine.horsePowers)}" data-orig="${hpShow(d.engine.horsePowers)}"
        title="填 5000 → 游戏里就显示 5000（实际写入 horsePowers=5000/${HP_FACTOR}）"></div>
      <div><label title="最大转速 maxRPM：发动机红线转速。改大 = 允许更高转速，配合马力提升极速/加速">maxRPM</label><input id="pw_rpm" value="${num(d.engine.maxRPM)}" data-orig="${num(d.engine.maxRPM)}" title="最大转速 maxRPM：改大 = 更高转速上限"></div>
      <div><label title="白板转速（方向机 speedYaw，度/秒，1:1 对应数据卡白板值）。王牌 ≈ 白板 ×0.85(mulSpeedYaw) ×0.6(gunnerSpeedDeflection) ≈ ×0.51，再乘乘员技能">白板转速（方向机）°/s</label><input id="pw_yaw" value="${num(d.turret.speedYaw)}" data-orig="${num(d.turret.speedYaw)}"
        title="填白板转速。想王牌=X，白板填 X÷0.51 左右"></div>
      <div><label title="白板转速（高低机 speedPitch，度/秒）。王牌 ≈ 白板 ×0.8(mulSpeedPitch)，再乘乘员技能">白板转速（高低机）°/s</label><input id="pw_pitch" value="${num(d.turret.speedPitch)}" data-orig="${num(d.turret.speedPitch)}"
        title="填白板转速。想王牌=X，白板填 X÷0.8 左右"></div>
      <div><label title="总弹量 = 载具 blk 的 commonWeapons/Weapon/bullets（主炮游戏里能带多少发）。多门炮请到「弹药」页按门各改各的">总弹量（主炮）★</label><input id="pw_bul" value="${num(d.turret.bullets)}" data-orig="${num(d.turret.bullets)}" title="总弹量（commonWeapons/Weapon/bullets）：游戏里主炮能带多少发。改大 = 带弹更多；改小 = 更少"></div>
    </div>
    <details class="fold"><summary>${esc(I18N.t('ui.text.11207'))} · 射界 / 炮镜 / 传动 / 反算</summary>
    <div class="hint" style="margin:var(--sp-2) 0 var(--sp-4);color:var(--warn)">⚠ ${esc(I18N.t('ui.text.11210'))}</div>
    <div class="kv" style="margin-top:var(--sp-5)">
      <div style="grid-column:1/-1;font-weight:600;color:var(--acc)">火炮射界（俯仰角 + 水平射界）</div>
      <div><label title="俯角下限 = limits.pitch[0]，负值表示能压多低（如 -5 = 俯角 5°）">俯角下限 °</label><input id="pw_pmin" value="${num((d.turret.pitch||{}).pitch?.[0])}" data-orig="${num((d.turret.pitch||{}).pitch?.[0])}" placeholder="如 -5"></div>
      <div><label title="仰角上限 = limits.pitch[1]，正值表示能抬多高（如 15 = 仰角 15°）">仰角上限 °</label><input id="pw_pmax" value="${num((d.turret.pitch||{}).pitch?.[1])}" data-orig="${num((d.turret.pitch||{}).pitch?.[1])}" placeholder="如 15"></div>
      <div><label title="左射界 = limits.yaw[0]（负 = 向左，如 -180 = 全向）">左射界 °</label><input id="pw_ymin" value="${num((d.turret.pitch||{}).yaw?.[0])}" data-orig="${num((d.turret.pitch||{}).yaw?.[0])}" placeholder="如 -180"></div>
      <div><label title="右射界 = limits.yaw[1]（正 = 向右，如 180 = 全向）">右射界 °</label><input id="pw_ymax" value="${num((d.turret.pitch||{}).yaw?.[1])}" data-orig="${num((d.turret.pitch||{}).yaw?.[1])}" placeholder="如 180"></div>
      <div class="hint" style="align-self:end;padding-bottom:var(--sp-3)">改多极端都行，穿模纯视觉、不影响开火/伤害。留空 = 不修改。<br><b style="color:var(--warn)">俯角受首上装甲模型限制：炮管下压会撞到车体首上装甲，实际俯角可能压不到设定值。</b></div>
    </div>
    <div class="kv" style="margin-top:var(--sp-5)">
      <div style="grid-column:1/-1;font-weight:600;color:var(--acc)">炮镜 / 望远镜放大倍率（FOV 越小 = 倍率越高，倍率 ≈ 60 ÷ FOV）</div>
      ${zoOpt('gunner','zoomOutFov','炮手镜 低倍 FOV','cockpit 块，广角视野角（度）')}
      ${zoOpt('gunner','zoomInFov','炮手镜 高倍 FOV','cockpit 块，放大视野角（度）')}
      ${zoOpt('commander','zoomOutFov','车长镜 低倍 FOV','commanderView 块')}
      ${zoOpt('commander','zoomInFov','车长镜 高倍 FOV','commanderView 块')}
    </div>
    <div class="kv" style="margin-top:var(--sp-5)">
      <div style="grid-column:1/-1;font-weight:600;color:var(--acc)">传动系统（速度上限 · 车体转向 · 档位传动比）</div>
      <div><label title="maxFwdSpeed：物理「速度上限」（引擎每帧封顶），不是实际极速。真实极速由 转速×档位比×驱动轮半径 决定（详见下方说明）。">前进速度上限 km/h</label><input data-trans="maxFwdSpeed" value="${num((d.transmission||{}).maxFwdSpeed)}" data-orig="${num((d.transmission||{}).maxFwdSpeed)}" title="物理封顶值，不是实际极速"></div>
      <div><label title="maxRevSpeed：倒车物理速度上限（km/h），同样不是实际极速">倒车速度上限 km/h</label><input data-trans="maxRevSpeed" value="${num((d.transmission||{}).maxRevSpeed)}" data-orig="${num((d.transmission||{}).maxRevSpeed)}" title="物理封顶值，不是实际极速"></div>
      <div><label title="maxAngSpeed：车体转向角速度上限（度/秒）">车体转向 °/s</label><input data-trans="maxAngSpeed" value="${num((d.transmission||{}).maxAngSpeed)}" data-orig="${num((d.transmission||{}).maxAngSpeed)}" title="车体转向角速度上限"></div>
      <div style="grid-column:1/-1"><span class="hint">${esc(I18N.t('ui.text.10001'))}</span></div>
      ${((d.transmission||{}).gearRatios||[]).map((r,i)=>{
        const kn=r<0?I18N.t('ui.js.515'):r===0?I18N.t('ui.js.516'):I18N.t('ui.js.517');
        return `<div><label title="${esc(I18N.t('ui.text.10012',{t1:i,t2:kn}))}">${esc(I18N.t('ui.text.9996',{t1:kn,t2:i}))}</label><input data-trans-gear="${i}" value="${num(r)}" data-orig="${num(r)}" title="${esc(I18N.t('ui.attr.243'))}"></div>`;
      }).join('')}
      <div style="grid-column:1/-1;font-weight:600;color:var(--acc);margin-top:var(--sp-3)">传动机构（真正决定极速 · VehiclePhys/mechanics）</div>
      <div><label title="driveGearRadius：驱动轮半径（米）。极速 ∝ 半径，调大 = 更快（过大加速变肉）。BT-5 实测 0.25">驱动轮半径 m</label><input data-trans="driveGearRadius" value="${num(tr.driveGearRadius)}" data-orig="${num(tr.driveGearRadius)}" placeholder="0.25" inputmode="decimal"></div>
      <div><label title="mainGearRatio：主减速比（最终传动）。极速 ∝ 1/主减速比，调小 = 更快（扭矩变小）">主减速比</label><input data-trans="mainGearRatio" value="${num(tr.mainGearRatio)}" data-orig="${num(tr.mainGearRatio)}" placeholder="1.88" inputmode="decimal"></div>
      <div><label title="sideGearRatio：侧减速比（左右侧传动）。极速 ∝ 1/侧减速比">侧减速比</label><input data-trans="sideGearRatio" value="${num(tr.sideGearRatio)}" data-orig="${num(tr.sideGearRatio)}" placeholder="4.4" inputmode="decimal"></div>
      <div><label title="maxBrakeForce：最大制动力（牛顿）。越大刹车/原地转向越猛">最大制动力 N</label><input data-trans="maxBrakeForce" value="${num(tr.maxBrakeForce)}" data-orig="${num(tr.maxBrakeForce)}" placeholder="40000" inputmode="decimal"></div>
      <div><label title="steerType：转向类型（clutch_braking 离合制动 / differential 差速转向 …）。老车多为 clutch_braking">转向类型</label><input data-trans="steerType" value="${esc(tr.steerType||'')}" data-orig="${esc(tr.steerType||'')}" placeholder="clutch_braking"></div>
      <div style="grid-column:1/-1" class="hint">${esc(I18N.t('ui.text.10000',{t1:num((tr.theory||{}).fwdKmh),t2:num((tr.theory||{}).revKmh),t3:num((tr.theory||{}).rpm),t4:num((tr.theory||{}).driveGearRadius),t5:num((tr.theory||{}).topRatio),t6:num((tr.theory||{}).mainGearRatio),t7:num((tr.theory||{}).sideGearRatio)}))}</div>
      <div><label title="按目标极速反算：填想要的 km/h，工具把「最高前进档」的档位比改成刚好跑到这个速度（用当前 maxRPM / 半径 / 主 / 侧减速比）。留空 = 不改">目标前进极速 km/h</label><input data-trans="targetFwdSpeed" data-orig="" value="" placeholder="例如 105" inputmode="decimal"></div>
      <div><label title="按目标倒车极速反算：填想要的 km/h，工具改倒档的档位比。留空 = 不改">目标倒车极速 km/h</label><input data-trans="targetRevSpeed" data-orig="" value="" placeholder="例如 20" inputmode="decimal"></div>
      <div style="grid-column:1/-1"><span class="hint">${esc(I18N.t('ui.text.10002'))}</span></div>
    </div>
    </details>
    ${(!air && d.amphibious && d.amphibious.has) ? (()=>{
      const am=d.amphibious||{}, jets=am.waterJet||[], vols=am.volumes||[];
      return `<details class="fold"><summary>两栖 / 水上推进 · 喷水 ${jets.length} 具 · 浮箱 ${vols.length} 个</summary>
        <div class="hint" style="margin:var(--sp-2) 0 var(--sp-4)">参考 ZLT11B 调参手册：<b>水中极速主要由 waterJet.thrust 决定</b>（先小步 ±5~10% 调）；浮箱主要影响吃水/姿态/稳性，对极速影响有限（过大反而掉速）。</div>
        <div class="kv">
          ${jets.map((j,i)=>`<div><label title="waterJet[${i}].thrust：喷水推进推力（主要决定水中极速）">喷水#${i+1} 推力 thrust</label><input data-amph="thrust" data-amph-jet="${i}" value="${num(j.thrust)}" data-orig="${num(j.thrust)}" inputmode="decimal"></div><div><label title="waterJet[${i}].reverseMult：水中倒车推力比例">喷水#${i+1} 倒车比例</label><input data-amph="reverseMult" data-amph-jet="${i}" value="${num(j.reverseMult)}" data-orig="${num(j.reverseMult)}" inputmode="decimal"></div>`).join('')}
        </div>
        <div style="margin:var(--sp-3) 0;display:flex;gap:var(--sp-3);flex-wrap:wrap;align-items:center">
          <button type="button" class="sm ghost" data-amph-mul="1.1">推力 ×1.1</button>
          <button type="button" class="sm ghost" data-amph-mul="1.05">推力 ×1.05</button>
          <button type="button" class="sm ghost" data-amph-mul="0.9">推力 ×0.9</button>
          <span class="hint">按手册：先调推力，每次 +5%~10%</span>
        </div>
        <div style="font-weight:600;color:var(--acc);margin:var(--sp-4) 0 var(--sp-1)">浮箱体积 floats/volume（x, y, z, 体积）</div>
        <div class="kv">
          ${vols.map((v,i)=>`<div><label>浮箱#${i+1} x</label><input data-amph="vol" data-amph-vol="${i}" data-amph-k="0" value="${num(v[0])}" data-orig="${num(v[0])}" inputmode="decimal"></div><div><label>浮箱#${i+1} y</label><input data-amph="vol" data-amph-vol="${i}" data-amph-k="1" value="${num(v[1])}" data-orig="${num(v[1])}" inputmode="decimal"></div><div><label>浮箱#${i+1} z</label><input data-amph="vol" data-amph-vol="${i}" data-amph-k="2" value="${num(v[2])}" data-orig="${num(v[2])}" inputmode="decimal"></div><div><label>浮箱#${i+1} 体积</label><input data-amph="vol" data-amph-vol="${i}" data-amph-k="3" value="${num(v[3])}" data-orig="${num(v[3])}" inputmode="decimal"></div>`).join('')}
        </div>
        <div id="amphExtraVols" style="display:contents"></div>
        <div style="margin:var(--sp-3) 0"><button type="button" class="sm ghost" id="amphAddVolBtn">＋ 加一个浮箱（默认 4.2, 1.5, 1.0, 1.6）</button></div>
      </details>`;
    })() : ''}
    <div class="hint">${air?'':`<button class="sm" id="btnOverheat" title="炮管过热参数（全局表）：连续射击多久过热 / 冷却多久 / 过热后残留温度。改一处影响所有载具">炮管过热（全局表）</button>　`}改完点右上角「保存并安装到游戏」一次性落盘。</div>
  </div>`;
}

export function zoOpt(slot,key,label,tip){
  const o=(A&&A.optics&&A.optics[slot])||{};
  const v=o[key];
  return `<div><label title="${esc(tip)}">${esc(label)}</label>
    <input data-opt="${slot}|${key}" value="${num(v)}" data-orig="${num(v)}" placeholder="无" title="${esc(tip)}（倍率 ≈ ${v?Math.round(600/v)/10:'—'}x）"></div>`;
}

export function renderPower(){
  const d=A;
  $('#tabbox').innerHTML=powerFieldsHtml(d);
  $$('#tabbox input').forEach(inp=>inp.addEventListener('input',()=>
    inp.classList.toggle('changed',inp.value!==inp.dataset.orig)));
  const ob=$('#btnOverheat'); if(ob) ob.onclick=overheatDialog;
  // fix353 两栖 / 水上：推力快捷倍率 + 加浮箱
  $$('#tabbox button[data-amph-mul]').forEach(b=>b.onclick=()=>{
    $$('#tabbox input[data-amph="thrust"]').forEach(inp=>{
      const v=parseFloat(inp.value); if(!isFinite(v)) return;
      inp.value=String(Math.round(v*Number(b.dataset.amphMul)));
      inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
    });
  });
  const amphAdd=$('#amphAddVolBtn');
  if(amphAdd) amphAdd.onclick=()=>{
    const box=$('#amphExtraVols'); if(!box) return;
    const n=Math.floor(box.querySelectorAll('input[data-amph-volnew]').length/4);
    box.insertAdjacentHTML('beforeend', `<div style="display:contents"><div><label>新浮箱 x</label><input data-amph="vol" data-amph-volnew="${n}" data-amph-k="0" value="4.2" data-orig=""></div><div><label>新浮箱 y</label><input data-amph="vol" data-amph-volnew="${n}" data-amph-k="1" value="1.5" data-orig=""></div><div><label>新浮箱 z</label><input data-amph="vol" data-amph-volnew="${n}" data-amph-k="2" value="1.0" data-orig=""></div><div><label>新浮箱 体积</label><input data-amph="vol" data-amph-volnew="${n}" data-amph-k="3" value="1.6" data-orig=""></div></div>`);
    box.querySelectorAll('input[data-amph-volnew]').forEach(inp=>inp.addEventListener('input',()=>inp.classList.toggle('changed',inp.value!==inp.dataset.orig)));
  };
}

export /* ===== 自 /js/pages/smoke.js 迁入（F2：消除页面间直接引用）===== */

/* 炮管过热（全局表，像装药能量密度）：arcade/realistic/hardcore 三模式 */
async function overheatDialog(){
  const j=await api('/api/overheat');
  if(!j||j.error){ toast('读取过热表失败：'+esc(j&&j.error)); return; }
  const modes=j.modes||{};
  const MODE_CN={arcade:'街机',realistic:'历史',hardcore:'全真'};
  const rows=Object.keys(MODE_CN).map(mn=>{
    const m=modes[mn]||{};
    const f=(key,label,tip)=>`<div><label title="${esc(tip)}">${esc(label)}</label>
      <input data-oh="${mn}|${key}" value="${num(m[key])}" data-orig="${num(m[key])}" title="${esc(tip)}"></div>`;
    return `<div class="hint" style="margin-top:var(--sp-5);font-weight:600;color:var(--acc)">${esc(MODE_CN[mn])}（${esc(mn)}）</div>
      <div class="kv">
        ${f('gunOverheatTime','炮管过热时间（秒）','连续射击多久后炮管过热')}
        ${f('gunOverheatCooldownTime','过热后冷却时间（秒）','过热后要等多久才能继续射击')}
        ${f('gunCooldownTime','普通冷却时间（秒）','单发后炮管冷却')}
        ${f('gunTempAfterOverheat','过热后残留温度','过热后温度降到多少（0~1）')}
      </div>`;
  }).join('');
  $('#dlg').innerHTML=`<h3>炮管过热参数（全局表）</h3>
    <div class="alert info">改的是 <code>gamedata/flightmodels/dm/overheat.blk</code>，<b>全局生效</b>（所有坦克/飞机共用）。
      过热时间越短 = 越容易过热；冷却时间越短 = 散热越快。</div>
    ${rows}
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="oh_go">应用</button></div>`;
  $('#dlg').classList.add('open');$('#mask').classList.add('open');
  $('#oh_go').onclick=async()=>{
    const modes_payload={};
    $$('#dlg input[data-oh]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      const [mn,key]=inp.dataset.oh.split('|');
      modes_payload[mn]=modes_payload[mn]||{};
      modes_payload[mn][key]=inp.value;
    });
    if(!Object.keys(modes_payload).length){ toast('没有改动'); return; }
    const r=await post('/api/save',{changes:[{kind:'overheat',modes:modes_payload}]});
    closeDlg();
    if(r.ok){toast('已写入内存（全局过热表）');appliedChanges++}
    else toast('失败：'+esc(r.results?.[0]?.error||r.error));
  };
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.powerFieldsHtml = powerFieldsHtml;
window.zoOpt = zoOpt;
window.renderPower = renderPower;
window.overheatDialog = overheatDialog;
