export /* ============================================================================
 * WT 改模工具 · 权重页（分房 BR）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/weight.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore weight。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* 顶层 battleRatings 在这个载具上的含义（飞机=空战，舰船=海战，坦克=地面） */
function brBaseTitle(kind){
  if(kind==='air'||kind==='helicopter') return '空战权重（battleRatings）';
  if(kind==='ship') return '海战权重（battleRatings）';
  if(kind==='tank') return '地面权重（battleRatings）';
  return '分模式权重（battleRatings）';
}

export function brHtml(d){
  const br=(d&&d.br)||{};
  const histBrNow=(br&&br.historicalBattleRating!=null)?String(br.historicalBattleRating):null;
  const yearlyBrNow=(br&&br.yearlyBattleRating!=null)?String(br.yearlyBattleRating):null;
  const histCard=`<div class="card"><h3>真实历史 / 真实年份 · 特殊模式 <span class="sub">Mod/historical_br</span></h3>
  <div class="alert info">两套特殊权重写成 WOP 模组 <code>Mod/historical_br</code>：<b>真实历史</b>（旧「历史权重」：按服役年份分段映射）→ <code>真实历史-历史-空战/陆战/海战</code>，地图用普通街机+历史并集；<b>真实年份</b>（1935=1.0，每年前进一档 1/3；1946 起从 6.0 继续，<b>不封顶</b>，2025 年到 32.3）→ <code>真实年份-街机/历史-空战/陆战/海战</code>，按难度用各自的普通地图池。<b>只有这些模式</b>用对应表；普通街机 / 历史 / 全真权重保持原值。</div>
  ${(histBrNow!=null||yearlyBrNow!=null)?`<div style="margin:var(--sp-2) 0 var(--sp-4)">本车特殊权重：${histBrNow!=null?`真实历史 <b style="color:var(--acc)">BR ${esc(histBrNow)}</b>`:''}${histBrNow!=null&&yearlyBrNow!=null?' · ':''}${yearlyBrNow!=null?`真实年份 <b style="color:var(--acc)">BR ${esc(yearlyBrNow)}</b>`:''}（仅对应模式）</div>`:''}
  <div style="display:flex;gap:var(--sp-4);flex-wrap:wrap">
    <button class="primary" id="btnHistBr">生成 / 刷新特殊权重模组</button>
    <button class="ghost" id="btnRestoreBr">停用特殊权重模组</button>
    <span class="hint" id="histBrMsg"></span></div></div>`;
  if(!br.found){
    return histCard + `<div class="card"><h3>（分房 BR） <span class="sub">${esc(d.unit)}</span></h3>
      <div class="alert">该载具不在 <code>data/unit-catalog.json</code> 里，无法修改分房权重。</div></div>`;
  }
  const b=br.battleRatings||{};
  const brm=br.battleRatingsByMode||{};
  const inp=(id,f,val,ph)=>`<input id="${id}" data-br="${f}" value="${num(val)}" data-orig="${num(val)}" placeholder="${esc(ph)}">`;
  /* battleRatingsByMode：只渲染 catalog 里真实存在的键，每个子字段独立可改 */
  const bymRows=[];
  Object.keys(brm).forEach(mode=>{
    const m=brm[mode];
    if(!m||typeof m!=='object'||Array.isArray(m)) return;
    Object.keys(m).forEach(sub=>{
      const f=mode+'.'+sub, v=num(m[sub]);
      bymRows.push(`<div><label>${esc(BR_BYM_LABEL[f]||f)}</label>
        <input data-br-bym="${esc(f)}" value="${v}" data-orig="${v}"
          placeholder="${esc('留空 = 不修改')}" title="${esc('独立字段：只写你填的值，留空表示这一项不动；不会再被 battleRatings 覆盖。')}"></div>`);
    });
  });
  return histCard + `<div class="card"><h3>权重（分房 BR） <span class="sub">${esc(d.unit)}</span></h3>
    <div class="alert info">权重会同时写两份数据：data/unit-catalog.json（分房匹配 / 收益 / 研发）和 char.vromfs.bin 的 config/wpcost.blk → economicRank*（载具卡片 / 科技树显示），按 round(economicRank / 3 + 1, 1) 互相换算，只写其中一份会出现「右上角是新值、卡片还是旧值」。battleRating 与街机 arcade 是同一个 BR，改一个会自动同步另一个。catalog 改前自动备份到 work/_before-br-*；char 随右上角「保存并安装到游戏」装机生效。</div>
    <div style="margin-top:var(--sp-5);font-weight:600;color:var(--acc)">${esc(brBaseTitle(d&&d.kind))}</div>
    <div class="kv">
      <div><label>等级 rank（整数）</label>${inp('br_rank','rank',br.rank,'如 4')}</div>
      <div><label>分房权重 battleRating</label>${inp('br_br','battleRating',br.battleRating,'如 7.0')}</div>
      <div><label>街机 arcade</label>${inp('br_arcade','arcade',b.arcade,'如 7.0')}</div>
      <div><label>历史 realistic</label>${inp('br_realistic','realistic',b.realistic,'如 6.7')}</div>
      <div><label>全真 simulator</label>${inp('br_simulator','simulator',b.simulator,'如 6.7')}</div>
    </div>
    ${bymRows.length?`<div style="margin-top:var(--sp-5);font-weight:600;color:var(--acc)">陆地 / 舰队权重（battleRatingsByMode）</div>
    <div class="kv">${bymRows.join('')}</div>`:''}
    <div class="hint">陆历 / 陆战全真 / 海战权重和上面的 battleRatings 互相独立：只写填了的字段，留空表示这一项不改，不会再随 battleRatings 自动同步。</div>
  </div>`;
}

export function renderBR(){
  try{
    const _y=(A&&A.year!=null)?(window.I18N?I18N.t('ui.text.11030',{t1:A.year}):('服役 '+A.year+' 年')):(window.I18N?I18N.t('ui.text.11031'):'无服役年份（历史权重不参与）');
    const _h=document.querySelector('#tabbox .card h3'); if(_h) _h.insertAdjacentHTML('beforeend',' <span class="sub">'+esc(_y)+'</span>');
  }catch(_e){}

  const d=A;
  $('#tabbox').innerHTML=brHtml(d);
  const markChanged=inp=>inp.classList.toggle('changed',inp.value!==inp.dataset.orig);
  $$('#tabbox input').forEach(inp=>inp.addEventListener('input',()=>markChanged(inp)));
  /* battleRating 与 arcade 在游戏里是同一个 BR（全库 3490 台 0 例外相等），
     分别被「分房」和「卡片显示」读取 → 界面里改一个就同步另一个，别让用户填出自相矛盾的值
     （后端 _write_catalog_br 也会强制统一，这里只是让界面先一致）。 */
  const brEl=$('#br_br'), acEl=$('#br_arcade');
  if(brEl&&acEl){
    brEl.addEventListener('input',()=>{ acEl.value=brEl.value; markChanged(acEl); });
    acEl.addEventListener('input',()=>{ brEl.value=acEl.value; markChanged(brEl); });
  }
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.brBaseTitle = brBaseTitle;
window.brHtml = brHtml;
window.renderBR = renderBR;

/* 历史权重 / 还原：事件委托（页面多次重渲染仍有效） */
document.addEventListener('click', async (ev)=>{
  const h=ev.target && ev.target.id;
  if(h!=='btnHistBr' && h!=='btnRestoreBr') return;
  const msg=document.getElementById('histBrMsg');
  if(msg) msg.textContent='处理中…';
  const kind=(h==='btnHistBr')?'historical_br':'restore_br';
  try{
    const j=await post('/api/save',{changes:[{kind}]});
    const r=(j.results||[])[0]||{};
    if(r.ok){
      const un=r.uncoveredUnits||[];
      let extra='';
      if(un.length){
        const head=un.slice(0,12).map(x=>esc(x.name||x.id)).join('、');
        const rlab=(r)=> (window.I18N?I18N.t(r==='prewar'?'ui.text.10986':'ui.text.10987'):(r==='prewar'?'一战/间战车，不参与映射':'无服役年份'));
        const all=un.map(x=>`<li>${esc(x.name||x.id)} <span class="hint">${esc(x.id)} · ${esc(rlab(x.reason))}</span></li>`).join('');
        const t1=(window.I18N?I18N.t('ui.text.10981',{t1:un.length}):('未覆盖 '+un.length+' 台'));
        const t2=(window.I18N?I18N.t('ui.text.10982'):'展开全部未覆盖载具');
        extra=`<div style="margin-top:var(--sp-3)"><b>${esc(t1)}</b>：${head}`
          + (un.length>12?`… <details><summary>${esc(t2)}</summary><ul style="max-height:220px;overflow:auto">${all}</ul></details>`:'')
          + `</div>`;
      }
      if(msg) msg.innerHTML = esc(r.note||'完成') + extra;
      try{ if(typeof loadUnits==='function') await loadUnits();
           if(typeof window['renderUnits']==='function') window['renderUnits'](); }catch(_e){}
    } else {
      if(msg) msg.textContent = '失败：'+esc(r.error||j.error||'');
      toast('失败：'+esc(r.error||j.error||''),9000,true);
    }
  }catch(e){ if(msg) msg.textContent='失败：'+esc(e.message||e); }
});
