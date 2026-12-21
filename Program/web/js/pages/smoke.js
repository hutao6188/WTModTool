export /* ============================================================================
 * WT 改模工具 · 烟雾页（B4 逐页迁移，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用页面渲染函数，
 *   所以页面函数必须保持经典脚本语义：顶层 function 声明天然进 window，
 *   全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03（在已有 pages/* 之后）：
 *   <script src="/js/pages/smoke.js?v=3.9.10"></script>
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
    if(g.launcherBlk) gren+=`<div class="hint" style="margin-top:var(--sp-2)">发射器：<code>${esc(g.launcherBlk)}</code></div>`;
    if(g.note) gren+=`<div class="hint" style="margin-top:var(--sp-1)">${esc(g.note)}</div>`;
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
    </div>${e.fx?`<div class="hint" style="margin-top:var(--sp-2)">特效：${esc(e.fx)}</div>`:''}</div>`;
  $('#tabbox').innerHTML=`<div class="alert info">烟雾系统三块：<b>抛射烟雾弹</b>（发射器）、<b>炮射烟雾弹</b>（特殊弹种）、<b>引擎烟 ESS</b>。范围/时长若在共享发射器或主炮里，改动会自动 clone 成 <code>_user</code> 副本，只影响这一台车。</div>${gren}${cannon}${eng}`;
  $$('#tabbox input, #tabbox select').forEach(inp=>inp.addEventListener('input',()=>changed(inp)));
  $$('#tabbox select[data-se-enable]').forEach(sel=>sel.addEventListener('change',()=>changed(sel)));
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.renderSmoke = renderSmoke;
