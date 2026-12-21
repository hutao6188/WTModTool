export /* ============================================================================
 * WT 改模工具 · 设置页（⚙ 更多 → 设置 / 左侧「设置」）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/settings.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore settings。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

function saveTreeFlag(){ try{ localStorage.setItem(TREE_FLAG_KEY,JSON.stringify({mode:TREE_FLAG.mode,code:TREE_FLAG.code})); }catch(_){} }

export /* 中文国名 → 国旗 code（'德国' → 'germany'）。COUNTRY_CN 里 country_uk 是 britain 的别名，取第一个命中。 */
function flagCodeOfCountry(cn){
  if(!cn) return '';
  for(const k in COUNTRY_CN){ if(COUNTRY_CN[k]===cn) return k.replace(/^country_/,''); }
  return '';
}

export /* 当前该显示哪面旗：指定旗优先；否则跟随当前树的国家（「全部」= 不显示）。 */
function treeFlagCode(){
  if(TREE_FLAG.mode==='manual'&&TREE_FLAG.code) return TREE_FLAG.code;
  return flagCodeOfCountry(FILTER.country);
}

export /* 国旗清单：优先读只读接口 /api/flag/list；旧版服务 / 启动还没就绪时退回 10 主国旗
   （不缓存兜底结果，下次打开设置会再试一次接口，服务重启后自动变全）。 */
async function loadFlagList(){
  if(FLAG_LIST) return FLAG_LIST;
  try{
    const j=await api('/api/flag/list');
    if(Array.isArray(j)&&j.length) FLAG_LIST=j;
  }catch(e){}
  if(FLAG_LIST) return FLAG_LIST;
  return CMP_COUNTRIES.map(c=>({code:c.code,en:c.en,cn:c.cn,main:true,group:'主国家'}));
}

export function flagGridHtml(flags){
  const btn=f=>'<button type="button" class="flag-opt" data-flag="'+esc(f.code)+'"'+
    ' title="'+esc(f.cn+' · '+f.en+'（country_'+f.code+'.avif）')+'">'+
    '<img src="/api/flag/'+encodeURIComponent(f.code)+'" alt="'+esc(f.cn)+'" loading="lazy" decoding="async">'+
    '<span class="nm">'+esc(f.cn)+'</span></button>';
  const main=flags.filter(f=>f.main), sub=flags.filter(f=>!f.main);
  return (main.length?'<div class="flag-sec-h">主国旗</div>'+main.map(btn).join(''):'')+
         (sub.length?'<div class="flag-sec-h">子国家 / 历史国旗</div>'+sub.map(btn).join(''):'');
}

export /* ===== 设置弹窗：「⚙ 更多 → 设置」与左侧图标栏「设置」共用（科技树背景旗 + 游戏目录） =====
   关键：点下去**立刻同步**出弹窗骨架（标题 + 读取中 + 关闭），再去 await 只读接口，
   数据回来后才填内容。否则首次打开要等 /api/config + /api/flag/list（冷启动可能几秒），
   用户点了没反应就会以为「点不开」。失败也把原因写进弹窗，不留空白。 */
async function openSettingsDialog(){
  const dlg=$('#dlg');
  dlg.innerHTML=`<h3>设置</h3>
    <div id="st_body"><p class="hint">读取中…（科技树背景旗 / 游戏目录）</p></div>
    <div class="foot"><button class="ghost" data-close>关闭</button>
      <button class="primary" id="gd_save" disabled>保存游戏目录</button></div>`;
  dlg.classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);

  let cur='', flags=null, errs=[];
  try{
    const c=await api('/api/config');
    if(c&&c.error) errs.push('游戏目录：'+c.error);
    else cur=c.gamePath||c.configured||'';
  }catch(e){ errs.push('游戏目录：'+e); }
  try{ flags=await loadFlagList(); }
  catch(e){ errs.push('国旗清单：'+e); }
  if(!Array.isArray(flags)||!flags.length){
    flags=CMP_COUNTRIES.map(c=>({code:c.code,en:c.en,cn:c.cn,main:true,group:'主国家'}));
  }
  const body=$('#st_body');
  if(!body) return;          // 等待期间已经切到别的弹窗（更新日志等），别把人家覆盖掉
  const fullList=flags.length>FLAG_MAIN_CODES.length;
  body.innerHTML=`${errs.length?'<div class="alert">读取失败：'+esc(errs.join('；'))+'（下面仍可用主国旗 / 手动填目录）</div>':''}
    <div class="settings-sec">
      <h4>科技树背景旗</h4>
      <div class="settings-row">
        <select id="st_flagmode" aria-label="科技树背景旗模式">
          <option value="auto">跟随当前国家（自动）</option>
          <option value="manual">指定某面旗（所有国家通用）</option>
        </select>
        <span class="hint">半透明水印铺在科技树后面，不挡点击；改完立即生效并记住（存本机浏览器）。</span>
      </div>
      <div id="st_flaggrid" class="flag-grid">${flagGridHtml(flags)}</div>
      ${fullList?'':'<p class="hint" style="margin:var(--sp-3) 0 0">当前服务暂不支持国旗清单（还没重启，或归档还在启动），先只列出 10 面主国旗；服务就绪 / 重启后可选全部 86 面（含子国家 / 历史国旗）。</p>'}
      <div id="st_flagprev" class="settings-preview"></div>
    </div>
    <div class="settings-sec" style="margin-top:var(--sp-7)">
      <h4>游戏目录</h4>
      <p class="hint" style="margin:0 0 var(--sp-5)">不同版本 / 安装位置请在此指定游戏根目录。判定标准：目录下存在 <code>client\\aces.vromfs.bin</code>。</p>
      <label for="gd_path" style="display:block;margin-bottom:var(--sp-3);font-size:12.5px">游戏根目录</label>
      <input id="gd_path" style="width:100%;box-sizing:border-box" placeholder="例如 F:\\WarThunderOffline" value="${esc(cur)}">
      <p class="hint" style="margin:var(--sp-4) 0 0">保存后写入 <code>config.json</code>，需<b>重启服务</b>（关闭后重新用「网页版」启动）才会生效。</p>
    </div>
    <div class="settings-sec" style="margin-top:var(--sp-7)">
      <h4>便捷更新</h4>
      <p class="hint" style="margin:0 0 var(--sp-4)">当前版本 <b id="st_ver">…</b>。一键从 GitHub 检查并更新到最新版；只覆盖代码文件（.py/.html/.bat 等），
        <code>config.json</code> / <code>cache</code> / <code>work</code> 备份 / 日志一律保留，更新前自动备份、失败自动回滚。</p>
      <div class="settings-row">
        <button class="sm" id="st_checkupd">检查更新</button>
        <button class="sm" id="st_applyupd" hidden>更新到最新版</button>
        <span class="hint" id="st_upd_msg">尚未检查</span>
      </div>
    </div>
    <div class="settings-sec" style="margin-top:var(--sp-7)">
      <h4>挂载权重限制</h4>
      <div class="settings-row">
        <label class="rwr-switch"><input type="checkbox" id="st_noloadoutbr">
          允许挂载超过动态权重（解除「所选挂载超过该载具在本场对局锁定的权重」限制）</label>
      </div>
      <p class="hint" id="st_noloadoutbr_msg" style="margin:var(--sp-3) 0 0">读取中…（关闭 = 原版校验，默认关闭）</p>
    </div>
    <div class="settings-sec" style="margin-top:var(--sp-7)">
      <h4>${esc(I18N.t('ui.text.11095'))}</h4>
      <p class="hint" style="margin:0 0 var(--sp-4)">${esc(I18N.t('ui.text.11096'))}</p>
      <div class="settings-row">
        <span class="hint" id="st_gp_msg">${esc(I18N.t('ui.text.11097'))}</span>
        <button class="sm" id="st_gp_apply">${esc(I18N.t('ui.text.11103'))}</button>
        <button class="sm ghost" id="st_gp_restore">${esc(I18N.t('ui.text.11104'))}</button>
      </div>
    </div>
    <div class="settings-sec" style="margin-top:var(--sp-7)">
      <h4>${esc(I18N.t('ui.text.10032'))}</h4>
      <div class="settings-row">
        <button class="sm" id="st_bcsync">${esc(I18N.t('ui.text.10033'))}</button>
        <span class="hint" id="st_bcsync_msg">${esc(I18N.t('ui.text.10034'))}</span>
      </div>
      <p class="hint" style="margin:var(--sp-3) 0 0">${esc(I18N.t('ui.text.10035'))}</p>
    </div>
    <div class="settings-sec" style="margin-top:var(--sp-7)">
      <h4>日本語表記</h4>
      <div class="settings-row">
        <select id="st_ja_notation" aria-label="日本語表記">
          <option value="kanji">伝統用語表記（補助翼／昇降舵／方向舵／襟翼）</option>
          <option value="katakana">現代用語表記（エルロン／エレベーター／ラダー／フラップ）</option>
        </select>
        <span class="hint">航空术语的表记方式，切换后刷新页面生效（仅日语模式）。</span>
      </div>
    </div>
    <div class="settings-sec" style="margin-top:var(--sp-7)">
      <h4>aces 权限自动修复</h4>
      <p class="hint" style="margin:0 0 var(--sp-4)">游戏（尤其以管理员身份）重建资源包后，
        <code>client/aces.vromfs.bin</code> 可能变成只有管理员可读 → 工具打不开 / 装机写不进去。
        注入补丁后会写进游戏的 <code>tools/rebuild_mod_resources.py</code>，以后每次重建自动把权限修回普通用户可读。</p>
      <div class="settings-row">
        <span class="hint" id="st_aces_msg">读取中…</span>
        <button class="sm" id="st_aces_apply">注入补丁</button>
        <button class="sm" id="st_aces_repair">立即修复权限</button>
        <button class="sm ghost" id="st_aces_restore">还原补丁</button>
      </div>
    </div>
    <div class="settings-sec" style="margin-top:var(--sp-7)">
      <h4>排障</h4>
      <p class="hint" style="margin:0 0 var(--sp-4)">接口报「内部错误（id=…）」时，完整 traceback 只写在本机工具目录的
        <code>_server_errors.log</code>，不会返回给页面（避免泄露本地路径/源码）。点下面按钮就能看。</p>
      <div class="settings-row">
        <label class="rwr-switch"><input type="checkbox" id="st_apidebug" ${API_DEBUG_ON()?'checked':''}>
          调试模式（接口错误附带完整 traceback）</label>
        <button class="sm" id="st_viewlog">查看错误日志</button>
      </div>
    </div>`;
  const sel=$('#st_flagmode'), grid=$('#st_flaggrid'), prev=$('#st_flagprev');
  const syncUI=()=>{
    if(sel) sel.value=TREE_FLAG.mode;
    if(grid){
      grid.classList.toggle('auto',TREE_FLAG.mode!=='manual');
      $$('#st_flaggrid .flag-opt').forEach(b=>b.classList.toggle(
        'on',TREE_FLAG.mode==='manual'&&b.dataset.flag===TREE_FLAG.code));
    }
    if(!prev) return;
    const code=treeFlagCode();
    const meta=flags.find(f=>f.code===code)||null;
    if(!code){
      prev.innerHTML='<span class="hint">当前不显示背景：「跟随当前国家」且国家是「全部」。选一个国家，或改成「指定某面旗」。</span>';
      return;
    }
    const why=(TREE_FLAG.mode==='manual')?'指定旗（所有国家通用）'
      :('跟随当前国家：'+esc(FILTER.country)+(FILTER.country==='全部'?'（选国家后才显示）':''));
    prev.innerHTML='<img src="/api/flag/'+encodeURIComponent(code)+'" alt="'+esc(meta?meta.cn:code)+'">'+
      '<div><b>'+esc(meta?meta.cn:code)+'</b>'+
      '<div class="hint">'+why+' · country_'+esc(code)+'.avif</div></div>';
  };
  if(sel) sel.onchange=()=>{
    TREE_FLAG.mode=(sel.value==='manual')?'manual':'auto';
    if(TREE_FLAG.mode==='manual'&&!TREE_FLAG.code){
      TREE_FLAG.code=flagCodeOfCountry(FILTER.country)||(flags[0]&&flags[0].code)||'';
    }
    saveTreeFlag(); syncUI(); applyTreeFlagBg();
  };
  // 点任意一面旗 → 直接进「指定某面旗」模式（比先切模式再点少一步）
  $$('#st_flaggrid .flag-opt').forEach(b=>b.onclick=()=>{
    TREE_FLAG.mode='manual'; TREE_FLAG.code=b.dataset.flag;
    saveTreeFlag(); syncUI(); applyTreeFlagBg();
  });
  syncUI();
  // 日本語表記：伝統用語（漢字）／現代用語（カタカナ），存本机浏览器，切完刷新
  const jaNot=$('#st_ja_notation');
  if(jaNot){
    try{ jaNot.value=localStorage.getItem('wt_ja_notation')||'kanji'; }catch(e){}
    jaNot.onchange=()=>{
      try{ localStorage.setItem('wt_ja_notation', jaNot.value); }catch(e){}
      location.reload();
    };
  }
  // 排障：调试模式（接口错误附带完整 traceback）
  const dbg=$('#st_apidebug');
  if(dbg) dbg.onchange=()=>{
    try{ localStorage.setItem('wt_api_debug', dbg.checked?'1':'0'); }catch(e){}
    toast(dbg.checked?'已开调试模式：接口错误会附带完整 traceback':'已关调试模式',4000);
  };
  // 排障：查看错误日志（后端只把 traceback 写进 _server_errors.log，不返回给页面）
  const vlog=$('#st_viewlog');
  if(vlog) vlog.onclick=viewErrorLog;
  const save=$('#gd_save'), inp=$('#gd_path');
  if(save){
    save.disabled=false;
    save.onclick=async()=>{
      save.disabled=true; save.textContent='保存中…';
      try{
        const r=await post('/api/config',{gamePath:inp.value});
        if(r.ok){ toast('已保存游戏目录：'+r.message+'（重启服务后生效）',6000); closeDlg(); }
        else toast('保存失败：'+esc(r.message||'未知错误'),6000);
      }catch(e){ toast('保存失败：'+esc(e),6000); }
      save.disabled=false; save.textContent='保存游戏目录';
    };
  }

  /* ---- 修复后端挂载清单：自制武器很久以前做的，可能没进 weapon-entitlements /
     respawn-support-catalog → 陆战（地面战）选不到/出生被判「无效挂载预设」（空战不受影响）。
     这里显示诊断（还差几台车）+ 一键补登记（走装机同一条 _sync_backend_catalogs）。 ---- */
  const bcSyncBtn=$('#st_bcsync'), bcSyncMsg=$('#st_bcsync_msg');
  const refreshBc=async()=>{
    if(!bcSyncMsg) return null;
    try{
      const d=await api('/api/backend-catalogs');
      if(!d||d.ok===false){ bcSyncMsg.textContent=I18N.t('ui.text.10036')+((d&&d.error)?('：'+d.error):''); return d; }
      if(!d.exists){ bcSyncMsg.textContent=I18N.t('ui.text.10038'); return d; }
      bcSyncMsg.textContent=I18N.t('ui.text.10037',{t1:d.missing||0,t2:(d.units||[]).length});
      return d;
    }catch(e){ bcSyncMsg.textContent=I18N.t('ui.text.10036'); return null; }
  };
  if(bcSyncBtn) bcSyncBtn.onclick=async()=>{
    const old=bcSyncMsg?bcSyncMsg.textContent:'';
    bcSyncBtn.disabled=true;
    if(bcSyncMsg) bcSyncMsg.textContent=I18N.t('ui.text.10039');
    try{
      const r=await post('/api/backend-catalogs/repair',{});
      if(r&&r.ok){
        toast(I18N.t('ui.text.10040',{t1:r.entitlementUnits||0,t2:r.catalogUnits||0}),10000);
      }else{
        toast(I18N.t('ui.text.10041')+'：'+esc((r&&r.error)||(r&&r.note)||''),14000);
        if(bcSyncMsg) bcSyncMsg.textContent=old;
      }
      await refreshBc();
    }catch(e){
      toast(I18N.t('ui.text.10041')+'：'+esc((e&&e.message)||e),14000);
      if(bcSyncMsg) bcSyncMsg.textContent=old;
    }
    bcSyncBtn.disabled=false;
  };
  refreshBc();
  /* ---- 便捷开关：解除「挂载超过权重」限制（写游戏 backend 补丁 + Mod/noloadoutbr + config） ---- */
  const nlbBox=$('#st_noloadoutbr'), nlbMsg=$('#st_noloadoutbr_msg');
  const refreshNlb=async()=>{
    try{
      const s=await api('/api/noloadoutbr');
      if(nlbBox) nlbBox.checked=!!s.active;
      if(nlbMsg){
        const parts=[];
        parts.push(s.active?'已开启（重启游戏后生效）'
          :((s.backendModLoader||s.backendDynamicBR||s.modFiles)?'未完全生效（可重新开关一次修复）':'已关闭（原版校验）'));
        parts.push('backend 补丁：'+((s.backendModLoader&&s.backendDynamicBR)?'已打':((s.backendModLoader||s.backendDynamicBR)?'不完整':'无')));
        parts.push('模组文件：'+(s.modFiles?'有':'无'));
        parts.push('config 启用：'+(s.enabled?'是':'否'));
        if(s.externalPatch) parts.push('检测到非本工具打的补丁（关闭时不会乱删，请手动确认）');
        if(s.error) parts.push('错误：'+s.error);
        nlbMsg.textContent=parts.join(' · ');
      }
      return s;
    }catch(e){ if(nlbMsg) nlbMsg.textContent='读取失败：'+(e&&e.message||e); return null; }
  };
  if(nlbBox) nlbBox.onchange=async()=>{
    const on=!!nlbBox.checked;
    nlbBox.disabled=true;
    const old=nlbMsg?nlbMsg.textContent:'';
    if(nlbMsg) nlbMsg.textContent=on?'正在开启（写 backend 补丁 + Mod/noloadoutbr + 启用）…':'正在关闭并还原…';
    try{
      const r=await post('/api/noloadoutbr',{on});
      if(r&&r.ok) toast(esc(r.note||'已保存'),10000);
      else toast('操作失败：'+esc((r&&r.error)||'未知错误'),14000);
      await refreshNlb();
    }catch(e){ toast('操作失败：'+esc(e&&e.message||e),14000); if(nlbMsg) nlbMsg.textContent=old; await refreshNlb(); }
    nlbBox.disabled=false;
  };
  refreshNlb();

  /* ---- fix300：界面补丁（科技树底部横向滚动 + 点击穿透；直接改 client/gui.vromfs.bin） ---- */
  const gpMsg=$('#st_gp_msg'), gpApply=$('#st_gp_apply'), gpRestore=$('#st_gp_restore');
  const refreshGp=async()=>{
    try{
      const s=await api('/api/gui-patch');
      if(gpMsg){
        const parts=[];
        if(s.error) parts.push(I18N.t('ui.text.11107')+s.error);
        else if(s.applied) parts.push(I18N.t('ui.text.11098'));
        else if(s.external) parts.push(I18N.t('ui.text.11101'));
        else if(s.partial) parts.push(I18N.t('ui.text.11100'));
        else parts.push(I18N.t('ui.text.11099'));
        if(s.gameRunning) parts.push(I18N.t('ui.text.11102'));
        if(s.guiSha256&&!s.manifestMatches) parts.push(I18N.t('ui.text.11109'));
        if(s.backup) parts.push(I18N.t('ui.text.11108',{t1:s.backup}));
        gpMsg.textContent=parts.join(' · ');
      }
      return s;
    }catch(e){ if(gpMsg) gpMsg.textContent=I18N.t('ui.text.11107')+((e&&e.message)||e); return null; }
  };
  const gpAct=(btn,action,working)=>{
    if(!btn) return;
    btn.onclick=async()=>{
      const old=gpMsg?gpMsg.textContent:'';
      btn.disabled=true;
      if(gpMsg) gpMsg.textContent=I18N.t('ui.text.'+working);
      try{
        const r=await post('/api/gui-patch',{action});
        if(r&&r.ok){ await refreshGp(); }
        else if(gpMsg){ gpMsg.textContent=I18N.t('ui.text.11107')+((r&&r.error)||''); }
      }catch(e){ if(gpMsg) gpMsg.textContent=I18N.t('ui.text.11107')+((e&&e.message)||e); if(old==='') refreshGp(); }
      btn.disabled=false;
    };
  };
  gpAct(gpApply,'apply',11105);
  gpAct(gpRestore,'restore',11106);
  refreshGp();

  /* ---- aces 权限自动修复（重建脚本补丁 + 立即修复） ---- */
  const acesMsg=$('#st_aces_msg');
  const refreshAces=async()=>{
    try{
      const s=await api('/api/aces-fix');
      const aces=s.aces||{};
      const readable=Object.values(aces).filter(v=>v==='readable').length;
      const total=Object.keys(aces).length;
      const parts=['重建脚本补丁：'+(s.patched?'已注入':'未注入')];
      if(total) parts.push('aces 可读：'+readable+'/'+total);
      if(s.lastRepair&&s.lastRepair.result){
        const fixed=Object.values(s.lastRepair.result).filter(v=>v==='readable'||v==='granted'||v==='reset').length;
        parts.push('上次修复：'+fixed+' 个');
      }
      if(s.error) parts.push('错误：'+s.error);
      if(acesMsg) acesMsg.textContent=parts.join(' · ');
      return s;
    }catch(e){ if(acesMsg) acesMsg.textContent='读取失败：'+(e&&e.message||e); return null; }
  };
  const acesAct=(btn,action,label)=>btn&&(btn.onclick=async()=>{
    btn.disabled=true;
    try{
      const r=await post('/api/aces-fix',{action});
      if(r&&r.ok) toast(label+'完成',9000);
      else toast(label+'失败：'+esc((r&&r.error)||'未知错误'),14000);
      await refreshAces();
    }catch(e){ toast(label+'失败：'+esc(e&&e.message||e),14000); }
    btn.disabled=false;
  });
  acesAct($('#st_aces_apply'),'apply','注入 aces 权限补丁');
  acesAct($('#st_aces_restore'),'restore','还原 aces 权限补丁');
  acesAct($('#st_aces_repair'),'repair','修复 aces 权限');
  refreshAces();

  /* ---- 便捷更新：检查更新 / 一键自更新（备份→替换→校验→失败回滚，只覆盖代码文件） ---- */
  const stVer=$('#st_ver'), chkBtn=$('#st_checkupd'), updBtn=$('#st_applyupd'), updMsg=$('#st_upd_msg');
  if(stVer){
    try{
      const s=await api('/api/status');
      if(stVer) stVer.textContent='v'+(s.toolVersion||'?');
    }catch(e){ if(stVer) stVer.textContent='v?'; }
  }
  if(chkBtn) chkBtn.onclick=async()=>{
    chkBtn.disabled=true;
    if(updMsg) updMsg.textContent='正在检查 GitHub（raw → api 双通道）…';
    try{
      const r=await api('/api/update/check');
      if(r.error){
        if(updMsg) updMsg.textContent='检查失败：'+r.error;
        if(updBtn) updBtn.hidden=true;
      }else if(r.hasUpdate){
        if(updMsg) updMsg.textContent='发现新版本 v'+r.latest+'（当前 v'+r.current+'）';
        if(updBtn){ updBtn.hidden=false; updBtn.textContent='更新到 v'+r.latest; }
      }else{
        if(updMsg) updMsg.textContent='已是最新 v'+(r.latest||r.current);
        if(updBtn) updBtn.hidden=true;
      }
    }catch(e){ if(updMsg) updMsg.textContent='检查失败：'+(e&&e.message||e); }
    chkBtn.disabled=false;
  };
  if(updBtn) updBtn.onclick=async()=>{
    if(!(await window.uiConfirm(I18N.t('ui.msg.016'))))return;
    updBtn.disabled=true; updBtn.textContent='更新中…';
    if(updMsg) updMsg.textContent='正在下载并替换（成功后需重启服务）…';
    try{
      const r=await post('/api/update/apply',{});
      if(r.ok){
        const n=(r.replaced||[]).length, d=(r.deferred||[]).length;
        if(updMsg) updMsg.textContent='更新成功：v'+r.latest+'（替换 '+n+' 个文件'+(d?'，'+d+' 个待重启':'')+'）→ 请重启服务生效';
        toast('更新成功：'+esc(r.message||'')+'（替换 '+n+' 个文件，备份 '+esc(r.backupDir||'')+'）',14000);
        if(updBtn){ updBtn.textContent='已更新，请重启'; updBtn.disabled=true; }
      }else{
        if(updMsg) updMsg.textContent='更新失败：'+(r.error||r.message||'未知');
        toast('更新失败：'+esc(r.error||r.message||'未知'),16000);
      }
    }catch(e){ if(updMsg) updMsg.textContent='更新失败：'+(e&&e.message||e); toast('更新失败：'+esc(e&&e.message||e),16000); }
    updBtn.disabled=false;
  };
}

export /* ===== 「设置 → 查看错误日志」：只读展示工具目录里的 _server_errors.log 末尾若干行 =====
   后端 500 默认只回短错误码（不泄露本地路径/源码），完整 traceback 落在日志文件里；
   排障时点这里直接看，不用跑去翻文件。 */
async function viewErrorLog(){
  const dlg=$('#dlg');
  dlg.innerHTML='<h3>错误日志</h3><p class="hint">读取中…</p>'
    +'<div class="foot"><button class="ghost" data-close>关闭</button></div>';
  dlg.classList.add('open'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  let j=null;
  try{ j=await api('/api/errors?limit=200'); }catch(e){ j={error:String(e)}; }
  const lines=(j&&j.lines)||[];
  const head=(j&&j.error)
    ? '<div class="alert">读取失败：'+esc(j.error)+'</div>'
    : (lines.length?'<p class="hint">文件：<code>'+esc(j.file||'_server_errors.log')+'</code>（工具目录下，最近 200 行）</p>'
                   :'<div class="alert">还没有内部错误记录（<code>'+esc((j&&j.file)||'_server_errors.log')+'</code> 不存在或为空）。</div>');
  dlg.innerHTML='<h3>错误日志</h3>'+head
    +(lines.length?`<pre class="mono" style="max-height:52vh;overflow:auto;white-space:pre-wrap;word-break:break-all;background:var(--bg2);border:1px solid var(--line);border-radius:6px;padding:var(--sp-5);font-size:11.5px">${esc(lines.join('\n'))}</pre>`:'')
    +'<div class="foot"><button class="ghost" data-close>关闭</button></div>';
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
}

/* ===== 自 legacy/03-app-main.js 迁入的「解析期绑定语句」
 * 行为等价：绑定从 03 解析期挪到本页脚本加载时，仍在用户可交互之前。
 * 二期 ESM 化时这些绑定改为 addEventListener 即可删除。 ===== */
$('#btnSettings').onclick=openSettingsDialog;


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.saveTreeFlag = saveTreeFlag;
window.flagCodeOfCountry = flagCodeOfCountry;
window.treeFlagCode = treeFlagCode;
window.loadFlagList = loadFlagList;
window.flagGridHtml = flagGridHtml;
window.openSettingsDialog = openSettingsDialog;
window.viewErrorLog = viewErrorLog;
