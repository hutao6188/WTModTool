
/* ===== 术语 tooltip（ref-01：低信息密度补充说明用 tooltip，不占版面）===== */
const GLOSSARY_TIPS = {
  "厚度": "标称装甲厚度（毫米）。只影响 X 光里的“厚度”显示，不改抗穿",
  "装甲质量": "抗穿系数，乘在厚度上。填 20 ≈ 抗穿变 20 倍；这才是真正生效的字段",
  "有效厚度上限": "抗穿计算最多按多少毫米算，超过部分被截断",
  "装甲材质": "材质类别：CHA_tank 铸造匀质 / RHA_tank 轧制匀质 / tank_structural_steel 结构钢",
  "弹链": "一条弹带里的弹种顺序，例如 穿甲→穿甲→高爆；决定射击时依次打出的弹",
  "弹巢容量": "这条弹带一共装几发",
  "载具携弹量": "这辆车能带多少发炮弹（受弹巢容量与备弹共同决定）",
  "马力": "发动机功率。数值越大加速/爬坡/极速越强，物理引擎直接读取",
  "转速": "发动机最高转速（RPM），影响功率曲线与极速",
  "方向机": "炮塔水平转动速度（度/秒），游戏内还要乘乘员技能",
  "高低机": "火炮俯仰速度（度/秒），游戏内还要乘乘员技能",
  "安装": "把当前改动打包写进游戏文件，约 2 分钟；会自动备份，可在“备份与回滚”里还原",
  "回滚": "把游戏文件恢复到某次备份的状态",
  "部件": "车上的单个零件，例如 superstructure_front_dm（首上装甲板）",
  "部位": "部件所属的组：车体 / 炮塔 / 炮盾",
};
$('#btnSyncMods').onclick = async () => {
  const btn = $('#btnSyncMods'); if (btn) { btn.disabled = true; btn.textContent = '同步中…'; }
  try {
    const r = await fetch('/api/modification-sync/repair-all', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'});
    const j = await r.json();
    if (!j || !j.ok) { toast(I18N.t('ui.toast.10784', {t1: (j && (j.error || (j.errors||[]).join('; '))) || ('HTTP ' + r.status)}), 'red'); return; }
    toast(I18N.t('ui.toast.10783', {t1: j.unitsScanned || 0, t2: j.unitsChanged || 0, t3: j.revision || 0}), 'ok');
  } catch (e) {
    toast(I18N.t('ui.toast.10784', {t1: String(e && e.message || e)}), 'red');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = I18N.t('ui.text.10781'); }
  }
};
$('#btnFixCrew').onclick = async () => {
  const btn = $('#btnFixCrew');
  if (btn) { btn.disabled = true; btn.textContent = '修复中…'; }
  try {
    const j = await post('/api/save', {changes:[{kind:'crew_repair'}]});
    if (!j || !j.ok) {
      const bad = ((j && j.results) || []).filter(r => !r.ok).map(r => r.error).join('；');
      toast((j && (j.error || bad)) || '修复失败', 'red'); return;
    }
    const rr = (j.results && j.results[0]) || {};
    if (rr.changedCount) {
      toast(I18N.t('ui.text.10924', {t1: rr.changedCount, t2: rr.revision || 0}), 'ok');
      const lines = (rr.changed || []).slice(0, 8).map(c => `${c.key} ${c.field}: ${c.before} → ${c.after}`).join('\n');
      if (lines) console.log('[crew_repair]\n' + lines);
    } else {
      toast(I18N.t('ui.text.10925'), 'ok');
    }
  } catch (e) { toast('修复失败：' + (e && e.message || e), 'red'); }
  finally {
    if (btn) { btn.disabled = false; btn.textContent = I18N.t('ui.text.10922'); }
  }
};
try {
  const b = $('#btnFixCrew');
  if (b) { b.textContent = I18N.t('ui.text.10922'); b.title = I18N.t('ui.text.10923'); }
} catch (e) {}

function applyGlossaryTips(root){
  const nodes = (root||document).querySelectorAll('label,th,td,button,span,b,strong,dt,summary,input');
  nodes.forEach(el=>{
    if (el.title) return;
    if (el.children && el.children.length) return;
    let txt = (el.tagName === 'INPUT' ? (el.placeholder||'') : el.textContent) || '';
    txt = txt.trim().replace(/[:：]\s*$/, '');
    if (!txt || txt.length > 12) return;
    const hit = GLOSSARY_TIPS[txt];
    if (hit) el.title = hit;
  });
}
applyGlossaryTips(document);
new MutationObserver(()=>applyGlossaryTips(document)).observe(document.body,{subtree:true,childList:true});

  /* ===== 免费声明：底部浅色密铺水印 + 防篡改自检 ===== */
  (function(){
    const NOTICE_SHA='8049a7f8b9751e9ccd52dee4f93bb1e16ee1ab1712592c305b2a56d7f488501d';
    const wm=document.getElementById('wm');
    const notice=wm?wm.dataset.notice:'';
    // 密铺：底部浅色多行水印，纯展示、不可选中、不可交互
    if(wm){
      const unit=notice+'　';
      const rows=5, cols=Math.max(30, Math.ceil(1600/unit.length));
      let frag='';
      for(let r=0;r<rows;r++){ frag+='<div class="wm-row">'+unit.repeat(cols)+'</div>'; }
      wm.innerHTML=frag;
    }
    // 适配窗口：水印只对齐右侧内容区里「卡片」的可见宽度（排掉页面内边距），
    // 避免在左右留白条里露出竖条；窗口缩放/切页签时重新定位。
    function layoutWm(){
      const host=document.getElementById('tabbox')||document.getElementById('content');
      if(!wm||!host) return;
      const r=host.getBoundingClientRect();
      const cs=getComputedStyle(host);
      const pl=parseFloat(cs.paddingLeft)||0, pr=parseFloat(cs.paddingRight)||0;
      // 用 clientWidth（不含右侧滚动条）+ clientLeft（不含边框）算可见宽度，
      // 否则滚动条那一竖条会漏出水印。
      const cw=host.clientWidth||0;
      const w=Math.max(0, cw-pl-pr);
      if(w<40){ wm.style.display='none'; return; }   // 内容区不可见（如弹药全屏视图）时不显示
      wm.style.display='';
      wm.style.left=(r.left+(host.clientLeft||0)+pl)+'px';
      wm.style.right='auto';
      wm.style.width=w+'px';
    }
    layoutWm();
    window.addEventListener('resize',layoutWm);
    const hostEl=document.getElementById('tabbox')||document.getElementById('content');
    if(hostEl) new ResizeObserver(layoutWm).observe(hostEl);
    // 防篡改：正文哈希失配（或水印被删）→ 全屏“文件已损坏”，禁用安装
    function integrityFail(msg){
      let ov=document.getElementById('integrityOverlay');
      if(!ov){
        ov=document.createElement('div');
        ov.id='integrityOverlay';
        ov.innerHTML='<div class="io-box"><h3>文件已损坏</h3>'
          +'<p>'+msg+'</p>'
          +'<p class="io-sub">本模组为免费创作，任何收费售卖均为诈骗。请从官方渠道重新获取完整文件。</p></div>';
        document.body.appendChild(ov);
      }
      // 记下原因：updateDirtyBadge() 用它给出「禁用原因」，并且**任何轮询都不会再把按钮点亮**
      // （以前只在这里 disabled=true，下一次轮询 N>0 就又变回可点，点下去才被服务端 403）
      INTEGRITY_BROKEN=String(msg||'水印校验失败').replace(/。$/,'');
      try{ updateDirtyBadge(); }catch(e){
        const bi=document.getElementById('btnInstall');
        if(bi){bi.disabled=true;bi.textContent='文件已损坏，已禁用安装';}
      }
    }
    (async()=>{
      try{
        const buf=new TextEncoder().encode(notice);
        const d=await crypto.subtle.digest('SHA-256',buf);
        const hex=[...new Uint8Array(d)].map(b=>b.toString(16).padStart(2,'0')).join('');
        if(hex!==NOTICE_SHA){ integrityFail('免费声明被篡改（哈希失配），请勿使用来路不明的修改版。'); }
      }catch(e){
        if(!notice){ integrityFail('免费声明水印缺失，文件不完整。'); }
      }
    })();
  })();

/* 顶栏：历史服役年代权重（全局一键） */
(function(){
  let _histStop=false;
  const _histBar=(label)=>{
    let box=document.getElementById('histProgBox');
    if(!box){
      box=document.createElement('div');
      box.id='histProgBox';
      box.style.cssText='position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:9999;width:min(420px,calc(100vw - 48px));padding:20px 22px;border-radius:16px;background:linear-gradient(140deg,#1d262e,#161b22 70%);border:1px solid #ffffff20;color:#edf3fa;box-shadow:0 24px 80px #0009;font:14px system-ui;color-scheme:dark';
      box.innerHTML='<div style="display:flex;align-items:center;gap:var(--sp-5);margin-bottom:var(--sp-7)"><span style="width:20px;height:20px;border-radius:50%;border:3px solid #51dec531;border-top-color:var(--viz-teal);display:inline-block;animation:hist-turn .95s linear infinite"></span><b style="font-size:16px">历史服役年代权重</b></div><div id="histProgText" style="margin-bottom:var(--sp-4);line-height:1.5"></div><div style="height:8px;border-radius:6px;background:#38424c;overflow:hidden"><i id="histProgFill" style="display:block;height:100%;width:0%;background:var(--viz-teal);transition:width .25s"></i></div><style>@keyframes hist-turn{to{transform:rotate(1turn)}}</style>';
      document.body.appendChild(box);
    }
    const t=document.getElementById('histProgText');
    if(t) t.textContent=label;
    return box;
  };
  const _histPoll=(label)=>{
    _histStop=false;
    const box=_histBar(label);
    const tick=async ()=>{
      if(_histStop) return;
      try{
        const st=await api('/api/status');
        const h=(st&&st.hist)||{};
        const fill=document.getElementById('histProgFill');
        const t=document.getElementById('histProgText');
        const lab=(h.label==='还原中')?(window.I18N?I18N.t('ui.text.10989'):'还原中'):(window.I18N?I18N.t('ui.text.10988'):'改动中');
        if(h.total>0 && fill && t){
          fill.style.width=Math.min(100,100*Number(h.done||0)/Number(h.total||1))+'%';
          t.textContent=(window.I18N?I18N.t('ui.text.10990',{t1:h.done||0,t2:h.total}):('已处理 '+(h.done||0)+'/'+h.total+' 台'))+' · '+lab;
        }
        if(h.active) setTimeout(tick,800);
      }catch(e){ setTimeout(tick,1200); }
    };
    setTimeout(tick,300);
    return box;
  };
  const _histClean=()=>{ _histStop=true; const b=document.getElementById('histProgBox'); if(b) setTimeout(()=>b.remove(),900); };
  const _histWait=async ()=>{
    /* 后台任务：轮询 /api/status 直到 hist.active=false 且 histResult 就绪 */
    for(let i=0;i<900;i++){
      try{
        const st=await api('/api/status');
        const h=(st&&st.hist)||{};
        const r=(st&&st.histResult)||{};
        if(!h.active && r && r.ok!==null && r.ok!==undefined) return r;
      }catch(_e){}
      await new Promise(x=>setTimeout(x,800));
    }
    return {ok:false, error:'等待后台任务超时'};
  };
  const bind=async (id, kind, busyText)=>{
    const btn=document.getElementById(id);
    if(!btn) return;
    btn.onclick=async ()=>{
      const old=btn.textContent;
      btn.disabled=true; btn.textContent=busyText;
      try{
        _histPoll(busyText);
        const j=await post('/api/save',{changes:[{kind}]});
        let r=(j&&j.results&&j.results[0])||{};
        if(r.ok && r.async){
          r=await _histWait();
          try{
            const _bt=document.getElementById('histProgText');
            const _bf=document.getElementById('histProgFill');
            if(_bt) _bt.textContent=(r&&(r.note||(r.ok?'完成':(r.error||'失败'))))||'完成';
            if(_bf) _bf.style.width='100%';
          }catch(_e){}
        }
        if(r.ok){
          let msg=r.note||'完成';
          if(r.ok && (r.uncovered>0)){
            msg += '；'+(window.I18N?I18N.t('ui.text.10981',{t1:r.uncovered}):('未覆盖 '+r.uncovered+' 台'));
          }
          toast(msg,'ok');
          /* 关键：历史权重改的是 data/unit-catalog.json，前端 UNITS 还是旧数据
             → 重拉 /api/units 并重渲染科技树/列表（否则 BR 数字不变）。 */
          try{
            if(typeof loadUnits==='function') await loadUnits();
            if(typeof buildFilters==='function') buildFilters();
            if(typeof renderUnits==='function') renderUnits();
            if(typeof syncDirtyFromServer==='function') syncDirtyFromServer();
          }catch(_e){ console.warn('units 刷新失败', _e); }
        }else{
          toast((r.error||(j&&j.error)||'失败'),'red');
        }
      }catch(e){ toast('失败：'+((e&&e.message)||e),'red'); }
      finally{ _histClean(); btn.disabled=false; btn.textContent=old; }
    };
  };
  bind('btnHistBrHdr','historical_br','调整中…');
  bind('btnRestoreBrHdr','restore_br','还原中…');
})();
