/* ============================================================================
 * WT 改模工具 · 烟雾页（B4 逐页迁移，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用页面渲染函数，
 *   所以页面函数必须保持经典脚本语义：顶层 function 声明天然进 window，
 *   全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03（在已有 pages/* 之后）：
 *   <script src="/js/pages/smoke.js?v=3.9.1"></script>
 * 维护：本文件只做逐字符搬运，**不要在这里顺手重构**；改逻辑请另开提交。
 *      迁回/回滚：python B4-migrate.py restore smoke（team/work/wtmodtool/refactor2）。
 * ========================================================================== */

/* 以下函数自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ==================================================================== 烟雾页 */
function renderSmoke(){
  const d=A, s=d.smoke||{};
  const numV=v=>(v==null||v==='')?'':num(v);
  const changed=inp=>inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  // 抛射烟雾弹
  const g=s.grenade||{};
  let gren=`<div class="card"><h3>抛射烟雾弹 <span class="sub">数量/齐射在载具 blk；范围/时长在发射器（改动会 clone 成 _user）</span></h3>`;
  if(!g.exists){
    gren+=`<div class="hint">该车没有抛射烟雾弹（无 tank_smoke_screen_system_mod）</div>`;
  }else{
    gren+=`<div class="kv">
      <div><label title="烟雾弹总数（Weapon.bullets）">数量</label><input data-sg-f="count" data-int="1" value="${numV(g.count)}" data-orig="${numV(g.count)}"></div>
      <div><label title="每次齐射数（Weapon.salvo）">齐射数</label><input data-sg-f="salvo" data-int="1" value="${numV(g.salvo)}" data-orig="${numV(g.salvo)}"></div>
      <div><label title="齐射间隔秒（Weapon.salvoDelay）">齐射间隔 s</label><input data-sg-f="salvoDelay" value="${numV(g.salvoDelay)}" data-orig="${numV(g.salvoDelay)}"></div>
      <div><label title="发烟范围米（rocket.smokeShellRad）">发烟范围 m</label><input data-sg-f="smokeShellRad" value="${numV(g.smokeShellRad)}" data-orig="${numV(g.smokeShellRad)}"></div>
      <div><label title="持续时间秒（rocket.smokeTime）">持续时间 s</label><input data-sg-f="smokeTime" value="${numV(g.smokeTime)}" data-orig="${numV(g.smokeTime)}"></div>
      <div><label title="激活延迟秒（rocket.smokeActivateTime）">激活延迟 s</label><input data-sg-f="smokeActivateTime" value="${numV(g.smokeActivateTime)}" data-orig="${numV(g.smokeActivateTime)}"></div>
    </div>`;
    if(g.launcherBlk) gren+=`<div class="hint" style="margin-top:4px">发射器：<code>${esc(g.launcherBlk)}</code></div>`;
    if(g.note) gren+=`<div class="hint" style="margin-top:2px">${esc(g.note)}</div>`;
  }
  gren+=`</div>`;
  // 炮射烟雾弹
  let cannon=`<div class="card"><h3>炮射烟雾弹 <span class="sub">特殊弹种 · 主炮 blk 里 bulletType 含 smoke 的弹</span></h3>`;
  if(!(s.cannon||[]).length){
    cannon+=`<div class="hint">该车主炮没有炮射烟雾弹（如 105mm_us_M416_Smoke / 100mm_ussr_Smoke）</div>`;
  }else{
    cannon+=(s.cannon||[]).map(c=>`<details class="fold" open><summary class="mono">${esc(c.modName)}${c.bulletName?' · '+esc(c.bulletName):''}</summary>
      <div class="kv">
        <div><label title="发烟范围米（bullet.smokeShellRad）">发烟范围 m</label><input data-sc-mod="${esc(c.modName)}" data-sc-f="smokeShellRad" value="${numV(c.smokeShellRad)}" data-orig="${numV(c.smokeShellRad)}"></div>
        <div><label title="发烟时长秒（bullet.smokeTime）">发烟时长 s</label><input data-sc-mod="${esc(c.modName)}" data-sc-f="smokeTime" value="${numV(c.smokeTime)}" data-orig="${numV(c.smokeTime)}"></div>
        <div><label title="激活延迟秒（bullet.smokeActivateTime）">激活延迟 s</label><input data-sc-mod="${esc(c.modName)}" data-sc-f="smokeActivateTime" value="${numV(c.smokeActivateTime)}" data-orig="${numV(c.smokeActivateTime)}"></div>
        <div><label title="携弹数（bullet.bulletCount）">数量</label><input data-sc-mod="${esc(c.modName)}" data-sc-f="bulletCount" data-int="1" value="${numV(c.bulletCount)}" data-orig="${numV(c.bulletCount)}"></div>
      </div></details>`).join('');
  }
  cannon+=`</div>`;
  // 引擎烟 ESS
  const e=s.engine||{};
  const eng=`<div class="card"><h3>引擎烟 ESS <span class="sub">排气烟幕 · 载具 blk 顶层 smokeScreen*</span></h3>
    <div class="kv">
      <div><label title="该车是否有引擎烟（modifications/tank_engine_smoke_screen_system）">引擎烟</label>
        <select data-se-enable data-orig="${e.available?'1':'0'}">
          <option value="1" ${e.available?'selected':''}>有 / 启用</option>
          <option value="0" ${!e.available?'selected':''}>无 / 停用</option>
        </select></div>
      <div><label title="发烟范围米（smokeScreenRad）">发烟范围 m</label><input data-se-f="rad" value="${numV(e.rad)}" data-orig="${numV(e.rad)}"></div>
      <div><label title="发烟时长秒（smokeScreenEffectTime）">发烟时长 s</label><input data-se-f="effectTime" value="${numV(e.effectTime)}" data-orig="${numV(e.effectTime)}"></div>
      <div><label title="激活时间秒（smokeScreenActivateTime）">激活时间 s</label><input data-se-f="activateTime" value="${numV(e.activateTime)}" data-orig="${numV(e.activateTime)}"></div>
    </div>${e.fx?`<div class="hint" style="margin-top:4px">特效：${esc(e.fx)}</div>`:''}</div>`;
  $('#tabbox').innerHTML=`<div class="alert info">烟雾系统三块：<b>抛射烟雾弹</b>（发射器）、<b>炮射烟雾弹</b>（特殊弹种）、<b>引擎烟 ESS</b>。范围/时长若在共享发射器或主炮里，改动会自动 clone 成 <code>_user</code> 副本，只影响这一台车。</div>${gren}${cannon}${eng}`;
  $$('#tabbox input, #tabbox select').forEach(inp=>inp.addEventListener('input',()=>changed(inp)));
  $$('#tabbox select[data-se-enable]').forEach(sel=>sel.addEventListener('change',()=>changed(sel)));
}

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
    return `<div class="hint" style="margin-top:10px;font-weight:600;color:var(--acc)">${esc(MODE_CN[mn])}（${esc(mn)}）</div>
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
