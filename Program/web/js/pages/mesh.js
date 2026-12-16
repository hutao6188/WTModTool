export /* ============================================================================
 * WT 改模工具 · 3D 装甲视图页（B4 逐页迁移，从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1：
 *   legacy/03 末尾的启动 IIFE 在解析结束后立刻（module 求值之前）就会调用页面渲染函数，
 *   所以页面函数必须保持经典脚本语义：顶层 function 声明天然进 window，
 *   全局符号集合与迁移前逐项相同，无需 window shim。
 * 加载：index.html 里紧跟 legacy/03（在已有 pages/* 之后）：
 *   <script src="/js/pages/mesh.js?v=3.9.7"></script>
 * 维护：本文件只做逐字符搬运，**不要在这里顺手重构**；改逻辑请另开提交。
 *      迁回/回滚：python B4-migrate.py restore mesh（team/work/wtmodtool/refactor2）。
 * ========================================================================== */

/* 以下函数自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

function wait3D(timeout=9000){
  return new Promise((res,rej)=>{
    const t0=Date.now();
    (function loop(){
      if(window.WT3D&&window.WT3D_READY) return res(window.WT3D);
      if(Date.now()-t0>timeout) return rej(new Error('three.js 模块没加载起来（/vendor/viewer3d.js）'));
      setTimeout(loop,120);
    })();
  });
}

export function qColor(q){
  const T=window.WT3D;
  const v=(q===null||q===undefined||q==='')?1:q;   // 没写 armorQuality 时按游戏缺省 1.0
  if(T&&T.qualityColor) return '#'+T.qualityColor(v).toString(16).padStart(6,'0');
  return '#d7dee8';
}

export function layerTag(layer,text){
  const cls={outer:'lg-outer',hull:'lg-hull',inner:'lg-inner',other:'lg-other'}[layer]||'lg-other';
  return `<span class="lg-tag ${cls}">${esc(text||LAYER_CN[layer]||layer)}</span>`;
}

export function v3Legend(){
  return `<div class="v3d-legend" id="v3-legend">
    ${LAYER_LEGEND.map(([k,solid,fill,txt])=>`<div class="row">
      <i style="background:${fill}"></i><b>${LAYER_CN[k]}</b><span>${esc(txt.split('·')[1]||txt)}</span></div>`).join('')}
    <div class="row sep"><i style="background:rgba(154,168,184,.35)"></i><b>底图</b>
      <span>外观模型粗块 26% 灰蓝（不可编辑）</span></div>
    <div class="row"><i style="background:#f97316"></i><b>发动机</b><span>橙色（来自 _xray 模型）</span></div>
  </div>`;
}

export function v3Shell(){
  const d=A, s=(V3&&V3.stats)||{};
  const o=V3OPT;
  const chip=(kind,k,cn,tip)=>`<button class="chip ${o[kind][k]?'on':'off'}" data-${kind}="${k}"
      aria-pressed="${o[kind][k]?'true':'false'}" title="${esc(tip||'点一下切换显隐')}">${esc(cn)}</button>`;
  /* 3D 里唯一对玩家暴露的筛选维度：6 个「部位/类别」。
     每一项都能用一句大白话指认"这块零件在车上属于什么"，玩家不需要先理解"层"这个概念。 */
  const K6=[
    ['hull','车体','车体主装甲：正面/侧面/顶部/底部的钢板、固定战斗室'],
    ['turret','炮塔','炮塔本体（炮塔座圈以上的装甲）'],
    ['mask','炮盾','炮盾 / 火炮防盾 / 炮耳轴'],
    ['shield','附加装甲','外部附加装甲：裙板、附加模块、装饰板（半透明渲染，可穿透看内部）'],
    ['inner','内部件','发动机、弹药架、乘员、油箱、复合装甲夹层等内部模块（压暗渲染，可改 hp/厚度）'],
    ['struct','机体结构件','翼梁、操纵钢索/连杆等被蒙皮包裹的结构件（单独分组，可改 hp）'],
    ['other','其它','履带、负重轮、悬挂、炮管、未归类件'],
  ];
  const kchip=([k,cn,tip])=>`<button class="chip ${o.kinds[k]?'on':'off'}" data-kinds="${k}"
      aria-pressed="${o.kinds[k]?'true':'false'}" title="${esc(tip)}">${esc(cn)}<span class="cnt" data-kc="${k}">0</span></button>`;
  return `<div class="card">
    <h3>3D 装甲视图 <span class="sub">按需解码 · 只在内存 · 最多缓存 4 份 · 不导出任何模型</span>
      <span class="tag" id="v3stats">${V3?`${s.triangles??0} 三角形 · ${s.submeshes??0} 子块 · 命中 ${s.matched??0}`:'读取中…'}</span></h3>
    <div class="alert info">左键拖动旋转 · 滚轮缩放 · 右键平移 · <b>单击</b>=高亮一块 · <b>再点同一块 / 点空白</b>=取消高亮 · <b>双击</b>=高亮并缩放到它。
      半透明的块是<b>外部装甲</b>（可穿透看内部），实心的是车体/炮塔主装甲，深色的是内部模块。
      改完点右上角 <b>保存并安装到游戏</b> 一次性落盘。</div>
    <div class="v3d-filters">
      <div class="v3d-fhead">
        <b>筛选</b>
        <span class="hint">点亮=显示，点熄=隐藏</span>
        <span class="sp"></span>
        <button type="button" class="sm ghost" id="v3d-reset-filter"
          title="把所有部位 / 层 / 搜索 / 勾选项恢复默认（不会改变当前高亮）">重置筛选</button>
      </div>
      <div class="v3d-frow"><span class="lb">部位</span>
        ${K6.map(kchip).join('')}
        <span class="hint" id="v3-layer-count"></span></div>
      <div class="v3d-frow"><span class="lb">搜索</span>
        <input id="v3-q" placeholder="部件名 / 中文注释 / DamageParts 名" value="${esc(o.q)}" style="width:230px">
        <label class="v3d-cb" title="只留下能对上 DamageParts、有装甲值的部件"><input type="checkbox" id="v3-onlyarmor" ${o.onlyArmor?'checked':''}>只显示有装甲的</label>
        <label class="v3d-cb" title="残骸默认不画；勾上后才显示被打坏的网格"><input type="checkbox" id="v3-dstr" ${o.destroyed?'checked':''}>显示损毁部件</label>
        <label class="v3d-cb" title="再解一份 _xray 模型（内部模块 / 发动机），体积更大"><input type="checkbox" id="v3-xray" ${o.xray?'checked':''}>X 光内部模块</label>
      </div>
      <div class="v3d-frow"><span class="lb">透明度</span>
        <input type="range" id="v3-op" min="0.2" max="1" step="0.05" value="${o.opacity}">
        <span class="opv" id="v3-opv">${Math.round(o.opacity*100)}%</span>
        <span class="hint">只影响外部装甲；hover/选中时自动提到 90%</span></div>
      <details class="v3d-adv">
        <summary>高级：按渲染层 / 车体位置交叉隐藏（一般不用动）</summary>
        <div class="v3d-frow"><span class="lb">渲染层</span>
          ${['outer','hull','inner','struct','other'].map(k=>chip('layers',k,LAYER_CN[k],'渲染层 '+LAYER_CN[k]+'：决定半透明/实心/压暗，不是位置')).join('')}
          <span class="hint">层 = 这块几何怎么画：外部附加装甲半透明、主装甲实心、内部件压暗</span></div>
        <div class="v3d-frow"><span class="lb">车体位置</span>
          ${['hull','turret','mask','other'].map(k=>chip('buckets',k,BUCKET_CN[k],'车体位置 '+BUCKET_CN[k]+'：和上面的部位是交叉条件')).join('')}
          <span class="hint">改这里会按「层 × 位置」重算上面的部位筛选</span></div>
      </details>
    </div>
    <div class="v3d-viewbar" role="toolbar" aria-label="3D 视图控制">
      <span class="lb">视图</span>
      <button type="button" class="sm ghost" id="v3-reset" title="把镜头恢复到默认的左前上方 3/4 视角">重置视角</button>
      <button type="button" class="sm ghost" data-v3-view="front" title="正前视图（机头朝你）">前</button>
      <button type="button" class="sm ghost" data-v3-view="back" title="正后视图">后</button>
      <button type="button" class="sm ghost" data-v3-view="top" title="顶视图">顶</button>
      <button type="button" class="sm ghost" data-v3-view="bottom" title="底视图">底</button>
      <button type="button" class="sm ghost" data-v3-view="left" title="左视图">左</button>
      <button type="button" class="sm ghost" data-v3-view="right" title="右视图">右</button>
      <button type="button" class="sm ghost" id="v3-body" title="车体底图只是外观粗块（26% 灰蓝、不可编辑），可以单独藏掉">隐藏车体底图</button>
      <button type="button" class="sm ghost" id="v3-fit" title="把镜头缩放到当前高亮的那一块（先在 3D 或列表里点一块）">缩放到选中</button>
      <span class="hint">鼠标：左键转 · 滚轮远近 · 右键平移</span>
    </div>
    <div class="card" style="margin-bottom:12px"><h3>批量 ERA（爆反）厚度/显示值 <span class="sub">勾选「装甲」页签里的 ERA 组，这里一键批量写</span></h3>
      <div class="toolbar">
        <label title="${esc(I18N.t('ui.text.10690'))}">${esc(I18N.t('ui.text.10790'))} <input id="v3_era_th" style="width:60px" placeholder="留空不改"></label>
        <label title="${esc(I18N.t('ui.text.10692'))}">${esc(I18N.t('ui.text.10693'))} <input id="v3_era_hp" style="width:60px" placeholder="留空不改"></label>
        <label title="${esc(I18N.t('ui.text.10694'))}">${esc(I18N.t('ui.text.10695'))} <input id="v3_era_sc" style="width:56px" placeholder="留空不改"></label>
        <label title="${esc(I18N.t('ui.text.10696'))}">${esc(I18N.t('ui.text.10697'))} <select id="v3_era_sh" style="width:78px"><option value="">—</option><option value="1">${esc(I18N.t('ui.text.10698'))}</option><option value="0">${esc(I18N.t('ui.text.10699'))}</option></select></label>
        <button class="primary" id="btnV3EraBatch">应用到勾选的 ERA 组</button>
        <button class="ghost" id="btnV3EraAll">全选 ERA 组</button>
        <button class="ghost" id="btnV3EraNone">清空</button>
        <span class="sp"></span>
        <span class="hint" id="v3_era_sel_cnt">已选 ${BATCH_ERA.size} 个 ERA 组</span>
      
        <div class="hint" style="margin-top:6px">${esc(I18N.t('ui.text.10791'))}</div></div>
    </div>
    <div id="v3d-wrap">
      <div>
        <div class="v3d-hl" id="v3d-hl"></div>
        <div class="card" id="v3d-panel"></div>
        <div class="card"><h3>部件（按部位分组） <span class="sub" id="v3d-count"></span>
            <span class="sp"></span><span class="hint">单击=高亮 · 双击=高亮+缩放</span></h3>
          <div id="v3d-list"><div class="empty" style="padding:8px">读取中…</div></div></div>
      </div>
      <div id="v3d">
        <div class="v3d-msg" id="v3d-msg">正在按需解码 ${esc(d.model||d.unit)} …</div>
        ${v3Legend()}
      </div>
    </div>
  </div>`;
}

export /* 面板：选中部件的层 / 部位 / 状态 / 装甲；选到发动机时给马力输入框 */
function v3Panel(){
/* fix309（只读阶段）：3D 面板 DamageEffects 受击强制切断规则（与装甲页同一套数据） */
function deFmtNum(v){ const n=Number(v); return isFinite(n)?String(Math.round(n*1000)/1000):String(v==null?'':v); }
function deFxHtml(name, cn, fx, forcedBy){
  fx=fx||{}; forcedBy=forcedBy||[];
  const selfRows=[];
  ['onHit','onKill'].forEach(md=>{
    (fx[md]||[]).forEach(r=>{
      const tg=Object.entries(r.targets||{}).map(([k,v])=>`${esc(k)}=${esc(deFmtNum(v))}`).join(' ');
      const oth=Object.entries(r.others||{}).map(([k,v])=>`${k}=${typeof v==='number'?deFmtNum(v):String(v)}`).join(' ');
      selfRows.push(`<tr><td>${esc(md)}</td>
        <td>${r.damage==null?esc(I18N.t('ui.text.11122')):esc(deFmtNum(r.damage))}${r.damageType?` <span class="hint">${esc(String(r.damageType))}</span>`:''}</td>
        <td>${r.cut==null?'—':esc(deFmtNum(r.cut))}</td><td>${tg||'—'}</td>
        <td class="hint">${esc(oth||'—')}</td></tr>`);
    });
  });
  const inRows=forcedBy.map(fb=>`<tr><td class="mono">${esc(fb.part)}</td><td>${esc(fb.md)}</td>
      <td>${fb.damage==null?esc(I18N.t('ui.text.11123')):esc(deFmtNum(fb.damage))}${fb.damageType?` <span class="hint">${esc(String(fb.damageType))}</span>`:''}</td>
      <td>${esc(name)}=${esc(deFmtNum(fb.value))}</td></tr>`).join('');
  return `<div class="de-fx" data-de-fx="${esc(name)}" style="margin:6px 0 10px;padding:6px 8px;border:1px solid var(--line);border-radius:8px">
    <div><b>${esc(cn||name)}</b> <span class="mono">${esc(name)}</span></div>
    <div style="margin-top:4px"><span class="tag">${esc(I18N.t('ui.text.11115'))}</span></div>
    ${selfRows.length?`<table><thead><tr><th>${esc(I18N.t('ui.text.11117'))}</th><th>${esc(I18N.t('ui.text.11118'))}</th><th>${esc(I18N.t('ui.text.11119'))}</th><th>${esc(I18N.t('ui.text.11120'))}</th><th>${esc(I18N.t('ui.text.11121'))}</th></tr></thead><tbody>${selfRows.join('')}</tbody></table>`:`<div class="hint">${esc(I18N.t('ui.text.11124'))}</div>`}
    ${inRows?`<div class="hint" style="margin:6px 0 2px">${esc(I18N.t('ui.text.11116'))}</div><table><thead><tr><th>${esc(I18N.t('ui.text.11115'))}</th><th>${esc(I18N.t('ui.text.11117'))}</th><th>${esc(I18N.t('ui.text.11118'))}</th><th>${esc(I18N.t('ui.text.11120'))}</th></tr></thead><tbody>${inRows}</tbody></table>`:''}</div>`;
}
function deFxBoxHtml(s){
  const a=(s&&s.armor)||null;
  if(!a) return '';
  const fx=a.effects||{}, fb=a.forcedBy||[];
  if(!Object.keys(fx).length && !fb.length) return '';
  return `<div class="de-fx-box" style="margin-top:10px"><h4 style="margin:8px 0 4px">${esc(I18N.t('ui.text.11113'))}</h4>
    <div class="hint">${esc(I18N.t('ui.text.11114'))}</div>${deFxHtml(s.part||s.name, s.cn||s.name, fx, fb)}</div>`;
}

  const p=$('#v3d-panel'); if(!p) return;
  const s=V3SEL, d=A, st=(V3&&V3.stats)||{};
  const eng=st.engine||{};
  /* fix297：3D 里点「弹药架」子块（X 光内部件；DM 部件名 = ammoStowages 里某格）→ 显示/改该格 count。
     数据来自 /api/mesh 的 ammoRacks（后端 ammo_rack_index）。单格改动走 data-stow-slot
     （06-collect → kind stowage_slot）；按钮 POST stowage_sync（= vehicle_bullets 的弹药架同步半边）。
     注意：这两个函数必须留在 v3Panel 内部（顶层 function 会进 GLOBAL-API 暴露面，check_web_surface 会报多）。 */
const v3RackHtml=(s)=>{
  const racks=(V3&&V3.ammoRacks)||{};
  const rk=(s&&s.part)?racks[s.part]:null;
  if(!rk) return '';
  const mis=rk.mismatch||'';
  const tag=mis==='capacity<bullets'?'<span class="tag bad">弹药架容量不足 ★</span>'
    :(mis==='capacity>bullets'?'<span class="tag warn">容量有余</span>':'<span class="tag ok">容量一致</span>');
  const note=mis==='capacity<bullets'
    ?`⚠ 本组弹药架合计 ${rk.capacity} < 总弹量 ${rk.bullets}：超出的 ${rk.bullets-rk.capacity} 发不会装填（开场就丢弃）——点下面「按总弹量同步本车弹药架」，或改「总弹量」。`
    :(mis==='capacity>bullets'
      ?`本组弹药架合计 ${rk.capacity} > 总弹量 ${rk.bullets}：战局按总弹量封顶，多余容量空着。`
      :'');
  return `<div class="row" style="margin-top:8px"><label>弹药架</label>
      <div class="mono">${esc(rk.stow)}/${esc(rk.group)} · 第 ${rk.slotIndex+1}/${rk.slotTotal} 格（${esc(rk.dm)}）${rk.blocks>1?` · ${rk.blocks} 块`:''} ${tag}</div></div>
    <div class="row"><label title="该格容量 count（弹药架容量 = 各格 count 之和）。只改这一格，其它格不动">本格数量 count</label>
      <input data-stow-slot="${esc(rk.stow+'|'+rk.group+'|'+rk.dm)}" value="${num(rk.count)}" data-orig="${num(rk.count)}" placeholder="留空不改" title="该格能装几发；只改这一格"></div>
    <div class="row"><label>本组合计 / 总弹量</label>
      <div class="mono">${rk.capacity} / ${rk.bullets} 发 <span class="hint">（总弹量=HUD 显示；实际可装填 = min(总弹量, 弹药架合计)）</span></div></div>
    ${note?`<div class="hint" style="color:var(--warn);margin:4px 0">${esc(note)}</div>`:''}
    <div style="margin:6px 0"><button type="button" class="sm" id="v3_stow_sync"
        title="把本车所有弹药架的 shells/charges 各格重新分配，使各组合计 = 总弹量（保留格数与 firstStage 标记；改装件 effects 覆写同步）">按总弹量同步本车弹药架</button>
      <span class="hint">本格数量改完点右上角「保存并安装到游戏」；点按钮=按总弹量重分配（写入内存后同样要保存安装）</span></div>
    <div class="hint" style="margin:2px 0">弹药架只有勾了「X 光内部模块」（?xray）才会出现；不勾时点不到弹药架子块。</div>`;
};
  const bindV3Rack=()=>{
  const b=$('#v3_stow_sync');
  if(!b) return;
  b.onclick=async()=>{
    b.disabled=true;
    try{
      const r=await post('/api/save',{changes:[{kind:'stowage_sync',unit:curUnit}]});
      const rr=(r.results||[])[0]||{};
      if(!r.ok||rr.ok===false){ toast('同步失败：'+esc(rr.error||r.error||''),12000,true); b.disabled=false; return; }
      const its=(rr.stowage||{}).items||[];
      appliedChanges++;
      toast('已按总弹量同步弹药架：'+its.length+' 架（'+(rr.changed?'已重分配各格 count':'本来一致')+'）——点「保存并安装到游戏」生效',12000);
      V3=null; V3KEY=null; V3SEL=null; V3SHOWN=null;
      await renderMesh();
    }catch(e){ toast('同步失败：'+esc((e&&e.message)||e),12000,true); b.disabled=false; }
  };
};
  /* 「当前高亮」条：和筛选彻底分开——筛选只管显示哪些块，这里只管"我现在点着哪一块"，
     并且永远有「清除高亮」这个可逆出口（玩家反馈：点了不知道选中了啥、也退不回去）。 */
  const hl=$('#v3d-hl');
  if(hl){
    if(!s){
      hl.innerHTML='<span class="v3d-hl-t">当前高亮：<b>无</b> —— 单击 3D 里的一块，或点下面列表的一层；再点同一块 / 点空白处取消。</span>';
    }else{
      hl.innerHTML=`<span class="v3d-hl-t">当前高亮：<b>${esc(s.cn||s.name)}</b>
        <span class="v3d-hl-sub">${esc(s.name)} · ${esc(s.bucketLabel||'')}${s.engine?' · 发动机':''}</span></span>
        <span class="sp"></span>
        <button type="button" class="sm ghost" id="v3d-hl-fit" title="缩放到这一块">缩放到它</button>
        <button type="button" class="sm ghost" id="v3d-hl-clear" title="取消高亮（在 3D 里点空白处也一样）">清除高亮</button>`;
      const bf=$('#v3d-hl-fit');
      if(bf) bf.onclick=()=>{const t=window.WT3D; if(t&&t.selectedIndex>=0) t.zoomToSub(t.selectedIndex);};
      const bc=$('#v3d-hl-clear');
      if(bc) bc.onclick=()=>{const t=window.WT3D; if(t) t.selectSub(null);};
    }
  }
  if(!s){
    const lay=st.layers||{};
    p.innerHTML=`<h3>部件装甲 <span class="sub">未选中</span></h3>
      <div class="empty">在 3D 里点一块，或点下面「部件（按部位分组）」里的层（双击 = 高亮并缩放到该块）。<br>
      半透明 = <b>外部装甲</b>；实心 = <b>车体/炮塔主装甲</b>；深色 = <b>内部模块</b>；
      浅灰蓝 = <b>外观模型粗块</b>（只有车形，没有装甲值）。</div>
      <div class="row"><label>当前分层</label><div class="mono">${['outer','hull','inner','other']
        .map(k=>`${LAYER_CN[k]} ${lay[k]??0}`).join(' · ')}</div></div>
      <div class="row"><label>损毁部件</label><div class="mono">${st.destroyed??0} 个（默认藏 ${st.hiddenByDefault??0}）
        ${st.onlyDestroyed?`· 仅损毁可用 ${st.onlyDestroyed}`:''}</div></div>
      <div class="row"><label>发动机</label><div class="mono">${esc(eng.note||'—')}</div></div>`;
    return;
  }
  const a=s.armor;
  const rackHtml=v3RackHtml(s);       // fix297：弹药架子块 → 弹药架信息 + 本格 count + 按总弹量同步
  const stateTag = s.state==='destroyed'
    ? `<span class="tag bad">${s.onlyDestroyed?'仅损毁模型可用':'损毁残骸'}</span>`
    : (s.standInFor?(s.standInWhy==='prefer_body'
        ? '<span class="tag ok">外观模型（游戏里可见的完好网格）</span>'
        : '<span class="tag ok">完好外观（伤害模型只有残骸，这是外观模型替身）</span>')
                   :'<span class="tag ok">完好</span>');
  const srcTag = (s.source==='xray' && !s.structure) ? '<span class="tag q">X 光内部模块</span>'
    : (s.structure ? '<span class="tag q">'+(s.layer==='struct'?'机体结构件':'内部件')+'</span>'
      : (s.role==='body'&&!s.standInFor ? '<span class="tag">外观模型粗块</span>' : ''));
  const head=`<h3>${esc(s.cn||s.name)} <span class="sub">${esc(s.name)}</span>
    ${layerTag(s.layer)}${srcTag}${stateTag}</h3>`;
  const layerRow=`<div class="row"><label>所属层</label>
    <div class="mono">${esc(s.layerLabel||LAYER_CN[s.layer]||s.layer)}
      <span class="hint">（${esc(s.layerWhy||'')}）</span></div></div>
    <div class="row"><label>所属部位</label><div class="mono">${esc(s.bucketLabel||'')
      }${s.zoneLabel?` · ${esc(s.zoneLabel)}`:''}${s.group?` · 组 ${esc(s.group)}`:''}</div></div>`;
  if(s.engine){
    const e=d.engine||{};
    const fromXray=s.source==='xray';
    p.innerHTML=head+layerRow+
      `<div class="alert info" style="margin:8px 0">发动机几何来自 <b>${fromXray?'_xray':'_dmg'}</b> 模型
       ${fromXray?'（该车 <code>_dmg</code> 里没有发动机网格）':'（该车 <code>_dmg</code> 里就有发动机网格）'}。
       马力写 <code>VehiclePhys/engine/horsePowers</code>（游戏显示 = horsePowers × ${HP_FACTOR}），改完点右上角「保存并安装到游戏」。</div>
      <div class="row"><label>马力（游戏显示值）★</label><input id="v3_eng_hp" data-eng="horsePowers"
        value="${hpShow(e.horsePowers)}" data-orig="${hpShow(e.horsePowers)}" placeholder="留空不改"
        title="填 5000 → 游戏里显示 5000（实际写 horsePowers=5000/${HP_FACTOR}）"></div>
      <div class="row"><label>maxRPM</label><input id="v3_eng_rpm" data-eng="maxRPM"
        value="${num(e.maxRPM)}" data-orig="${num(e.maxRPM)}" placeholder="留空不改"></div>
      ${s.armor?`<div class="row"><label title="${esc(ARMOR_TIPS.hp)}">生命值 hp</label><input data-g="${esc(s.group||'')}" data-n="${esc(s.part||s.name)}" data-f="hp" data-link="armor|${esc(s.group||'')}|${esc(s.part||s.name)}|hp" value="${num(s.armor.hp)}" data-orig="${num(s.armor.hp)}" placeholder="留空不改" title="${esc(ARMOR_TIPS.hp)}"></div>`:''}
      <div class="hint" style="margin-top:6px">${esc(eng.note||'')}</div>`+deFxBoxHtml(s)+rackHtml;
    bindV3PanelInputs();          // 必须等 innerHTML 落进 DOM 之后才能挂监听
    bindV3Rack();
    return;
  }
  if(!a){
    p.innerHTML=head+layerRow+
      `<div class="empty">这块是<b>${s.role==='body'?'外观模型粗块':'没有对应 DamageParts 的部件'}</b>，
      ${s.structure?'没有找到对应 DamageParts 记录（可能是纯视觉/挂点节点），暂无 hp 可改。':'没有可以在这里改的装甲值。'}<br>
      要改车体首上/炮塔正面的装甲，请到「装甲」页签的表格里改（那才是真正生效的地方）。</div>`+rackHtml;
    bindV3Rack();
    return;
  }
  const g=s.group||'', n=s.part||s.name;
  const inp=(f,v,ph,tip)=>`<input data-g="${esc(g)}" data-n="${esc(n)}" data-f="${f}" data-link="armor|${esc(g)}|${esc(n)}|${f}"
      value="${num(v)}" data-orig="${num(v)}" placeholder="${ph}" ${tip?`title="${esc(tip)}"`:''}>`;
  const eff=armorEff({thickness:a.thickness,quality:a.quality});
  p.innerHTML=head+layerRow+
    `<div class="row"><label title="${esc(ARMOR_TIPS.armorThickness)}">标称厚度</label>${inp('thickness',a.thickness,'留空不改',ARMOR_TIPS.armorThickness)}</div>
    <div class="row"><label title="${esc(ARMOR_TIPS.armorQuality)}">装甲质量 ★</label>${inp('quality',a.quality,'留空不改',ARMOR_TIPS.armorQuality)}</div>
    <div class="row"><label title="${esc(ARMOR_TIPS.armorClass)}">装甲材质</label>${matSelect(`data-g="${esc(g)}" data-n="${esc(n)}" data-f="class" data-orig="${esc(a.class==null?'':a.class)}" title="${esc(ARMOR_TIPS.armorClass)}"`, a.class)}</div>
    <div class="row"><label title="${esc(ARMOR_TIPS.hp)}">生命值 hp</label>${inp('hp',a.hp,'留空不改',ARMOR_TIPS.hp)}</div>
    <div class="row"><label title="${esc(ARMOR_TIPS.armorEffectiveThicknessMax)}">有效上限</label>${inp('max',a.max,'留空不改',ARMOR_TIPS.armorEffectiveThicknessMax)}</div>
    <div class="row"><label>有效抗穿</label><div class="mono" id="v3-eff" title="有效抗穿 ≈ 标称厚度 × 装甲质量（未含角度修正）">${eff}</div></div>
    <div class="hint" style="margin-top:8px">★ = 真正乘到抗穿上的系数。厚度只影响 X 光显示。
      ${a.inherited&&a.inherited.quality?'<br>当前质量是<b>继承组值</b>，填数会写在这块板自己的节点上。':''}</div>`+deFxBoxHtml(s)+rackHtml;
  bindV3PanelInputs();            // 同上：先落 DOM 再挂监听
  bindV3Rack();
}

export function bindV3PanelInputs(){
  $$('#v3d-panel input,#v3d-panel select').forEach(el=>{
    el.addEventListener('input',()=>{
      el.classList.toggle('changed',el.value!==el.dataset.orig);
      // 改装甲质量时立刻给这块板上色，直观看出"哪块被加强了"
      if(el.dataset.f==='quality'&&window.WT3D){
        const n=el.dataset.n;
        window.WT3D.setArmorQuality(n,el.value.trim()===''?null:el.value.trim());
        const it=$(`#v3d-list .it.on .v3d-swatch`);
        if(it) it.style.background=qColor(el.value.trim()===''?null:el.value.trim());
      }
      // 有效抗穿实时预览（④）
      if(el.dataset.f==='thickness'||el.dataset.f==='quality'){
        const box=$('#v3-eff');
        if(box){
          const t=$('#v3d-panel input[data-f="thickness"]'), q=$('#v3d-panel input[data-f="quality"]');
          const tv=t?parseFloat(t.value):NaN, qv=q?parseFloat(q.value):NaN;
          box.textContent=(!isNaN(tv)&&!isNaN(qv))?((Math.round(tv*qv*10)/10)+' mm'):'—';
        }
      }
    });
  });
  return '';
}

export /* 列表：按「部位」聚合，每个部位下面才是具体的层/板（复杂复合装甲一个部位可能有 5~10 层，
   默认折叠 >8 层的部位，避免一上来把几十层平铺给玩家）。行的单击/双击由 bindV3Shell 的事件委托接管。 */
function v3List(){
  const box=$('#v3d-list'); if(!box||!V3) return;
  const T=window.WT3D;
  /* 6 部位归类：外部层→附加装甲；内部层→内部件；主装甲层再按 bucket 分车体/炮塔/炮盾；
     其它层→其它。和装甲页 kindOfArmorPart / viewer3d.partKind 同一套规则。
     （内联而不是调用 kindOfSub：selftest 只把这几个函数抠出来单跑，不能依赖外部函数。） */
  const kindOf=s=>{
    const L=s.layer||'other';
    if(L==='outer') return 'shield';
    if(L==='inner') return 'inner';
    if(L==='struct') return 'struct';
    if(L==='hull'){
      const b=s.bucket||'other';
      return (b==='hull'||b==='turret'||b==='mask')?b:'other';
    }
    return 'other';
  };
  const rows=[];
  V3.submeshes.forEach((s,i)=>{
    if(!(s.role==='part'||s.part)) return;          // 只列可点选的（含完好替身）
    if(T&&!(i<0)&&!T.isVisible(i)) return;          // 被筛掉的隐藏
    rows.push([s,i]);
  });
  const parts=V3.submeshes.filter(s=>s.role==='part').length;
  const cnt=$('#v3d-count');
  if(cnt) cnt.textContent=`${rows.length} 行 / 共 ${V3.submeshes.length} 子块 · 可点选 ${parts}`;
  const lc=$('#v3-layer-count');
  if(lc){
    const vis=V3.submeshes.filter((s,i)=>T?T.isVisible(i):true);
    const by={outer:0,hull:0,inner:0,struct:0,other:0};
    vis.forEach(s=>{by[s.layer||'other']=(by[s.layer||'other']||0)+1});
    const hidden=V3.submeshes.length-vis.length;
    lc.textContent=`显示 ${vis.length} / ${V3.submeshes.length} 个子块`
      +`${hidden?` · 已筛掉 ${hidden}`:''}`
      +`　外部 ${by.outer} · 车体 ${by.hull} · 内部 ${by.inner} · 结构 ${by.struct} · 其它 ${by.other}`;
  }
  // 部位 chip 上的「该部位共几层」角标（不管当前筛没筛，都显示总层数，玩家心里有数）
  const kindTotal={};
  V3.submeshes.forEach(s=>{const k=kindOf(s); kindTotal[k]=(kindTotal[k]||0)+1;});
  $$('#tabbox .chip[data-kinds]').forEach(ch=>{
    const n=kindTotal[ch.dataset.kinds]||0;
    const b=ch.querySelector('.cnt');
    if(b) b.textContent=String(n);
    ch.disabled=!n;                       // 这台车没有这一类（如没解 X 光时的「内部件」）→ 置灰，
    if(!n) ch.title='这台车的模型里没有这一类零件';   // 别让人点了没反应还以为坏了
  });
  const K6=[['hull','车体'],['turret','炮塔'],['mask','炮盾'],['shield','附加装甲'],['inner','内部件'],['struct','机体结构件'],['other','其它']];
  const byKind={};
  rows.forEach(([s,i])=>{const k=kindOf(s); (byKind[k]||(byKind[k]=[])).push([s,i]);});
  box.innerHTML=K6.map(([k,cn])=>{
    const arr=byKind[k]; if(!arr||!arr.length) return '';
    const open=arr.length<=8;                 // 复杂装甲：>8 层默认折叠，点开才看层
    const rowHtml=arr.map(([s,i])=>{
      const a=s.armor||null;
      const meta=a?(a.thickness!=null?num(a.thickness)+' mm':'厚度 —')
          +(a.quality!=null?' · ×'+num(a.quality):'')
          +(a.class?' · '+esc(a.class):''):'无装甲值';
      const sw=`<span class="v3d-swatch" style="background:${qColor(a&&a.quality)}"></span>`;
      const badges=[
        layerTag(s.layer),
        s.state==='destroyed'?`<span class="tag bad">${s.onlyDestroyed?'仅损毁':'残骸'}</span>`:'',
        s.standInFor?'<span class="tag">替身</span>':'',
        s.engine?'<span class="tag q">发动机</span>':'',
        s.part?'':'<span class="tag bad">未对应</span>',
      ].join('');
      return `<div class="it ${V3SEL&&V3SEL===s?'on':''}" data-i="${i}"
        title="${esc(s.name)}${s.layerWhy?'\n'+esc(s.layerWhy):''}">${sw}<span class="lay-name">${esc(s.name)}</span>
        ${s.cn?`<span class="cn">${esc(s.cn)}</span>`:''}<span class="lay-meta">${meta}</span>${badges}</div>`;
    }).join('');
    return `<details class="v3d-lay-grp" data-kind="${k}" ${open?'open':''}>
      <summary><b>${cn}</b><span class="cnt">${arr.length===(kindTotal[k]||arr.length)?arr.length:arr.length+'/'+kindTotal[k]} 层</span>
        ${open?'':`<span class="v3d-note">该部位 ${arr.length} 层，点这里展开</span>`}
        <span class="sp"></span>
        <button type="button" class="sm ghost v3d-only" data-only="${k}"
          title="只在 3D 里显示「${cn}」，看这一块的整体装甲；用「重置筛选」恢复">只看</button></summary>
      <div class="v3d-lay-list">${rowHtml}</div></details>`;
  }).join('')||'<div class="empty" style="padding:8px">当前筛选下一个可点选部件都没有 —— 点「重置筛选」，或放宽部位 / 搜索 / 两个勾选项再看看</div>';
}

export async function v3Select(idx){
  await flushPendingEdits();          // 先落盘 3D 面板里未写入的马力/装甲改动，避免 v3Panel 重渲染冲掉
  const T=window.WT3D, list=$('#v3d-list');
  V3SEL=(idx===null||idx===undefined||idx<0)?null:V3.submeshes[idx];
  if(V3SEL&&V3SEL.part) WANTPART=V3SEL.part;
  if(list) $$('#v3d-list .it').forEach(el=>el.classList.toggle('on',+el.dataset.i===idx));
  v3Panel();
  const sel=$('#v3d-list .it.on'); if(sel&&sel.scrollIntoView) sel.scrollIntoView({block:'nearest'});
}

export /* 把页面的筛选状态灌给 3D 视图 */
function v3PushFilters(T){
  if(!T) return;
  T.setFilter({layers:V3OPT.layers,buckets:V3OPT.buckets,kinds:V3OPT.kinds,
    q:V3OPT.q,onlyArmor:V3OPT.onlyArmor});
  T.setDestroyedVisible(V3OPT.destroyed);
  T.setBodyVisible(V3OPT.showBody);
  T.setOpacity(V3OPT.opacity);
}

export /* 同步 6 部位 / 渲染层 / 车体位置 三排 chip 的选中外观（只改外观，不动数据） */
function syncV3Chips(){
  const set=(sel,obj)=>$$(sel).forEach(b=>{
    const k=b.dataset.kinds||b.dataset.layers||b.dataset.buckets;
    const on=!!obj[k];
    b.classList.toggle('on',on); b.classList.toggle('off',!on);
    b.setAttribute('aria-pressed',on?'true':'false');
  });
  set('#tabbox .chip[data-kinds]', V3OPT.kinds);
  set('#tabbox .chip[data-layers]', V3OPT.layers);
  set('#tabbox .chip[data-buckets]', V3OPT.buckets);
}

export function bindV3Shell(){
  // 绑定时 viewer3d.js 可能还没加载完，所以不能把 window.WT3D 存成常量：每个回调现取一次。
  const T=()=>window.WT3D;
  /* ===== 视图控制（高亮/镜头）===== */
  $('#v3-reset').onclick=()=>{const t=T(); if(t) t.resetView();};
  $$('#tabbox [data-v3-view]').forEach(btn=>{
    btn.onclick=()=>{ const t=T(); if(t) t.setView(btn.dataset.v3View); };
  });
  $('#v3-body').onclick=()=>{
    V3OPT.showBody=!V3OPT.showBody;
    $('#v3-body').textContent=V3OPT.showBody?'隐藏车体底图':'显示车体底图';
    const t=T(); if(t) t.setBodyVisible(V3OPT.showBody); else v3List();
  };
  $('#v3-fit').onclick=()=>{
    const t=T();
    if(!t) return;
    const i=t.selectedIndex;
    if(i===undefined||i<0){ toast('先在 3D 里点一块，或在右边列表里点一行'); return; }
    if(!t.isVisible(i)){ toast('这块当前被筛掉了，先点「重置筛选」或放宽部位'); return; }
    t.zoomToSub(i);
  };
  /* ===== 筛选（只负责"显示哪些"）===== */
  $('#v3d-reset-filter').onclick=()=>{
    // 恢复默认：所有部位/层/位置都显示、搜索清空、两个勾选关掉（不动高亮、透明度、X 光数据源）
    ['outer','hull','inner','struct','other'].forEach(k=>{V3OPT.layers[k]=true});
    ['hull','turret','mask','other'].forEach(k=>{V3OPT.buckets[k]=true});
    ['hull','turret','mask','shield','inner','struct','other'].forEach(k=>{V3OPT.kinds[k]=true});
    V3OPT.q=''; V3OPT.onlyArmor=false; V3OPT.destroyed=false;
    const q=$('#v3-q'); if(q) q.value='';
    const oa=$('#v3-onlyarmor'); if(oa) oa.checked=false;
    const ds=$('#v3-dstr'); if(ds) ds.checked=false;
    syncV3Chips();
    const t=T();
    if(t){
      t.setFilter({layers:V3OPT.layers,buckets:V3OPT.buckets,kinds:V3OPT.kinds,q:'',onlyArmor:false});
      t.setDestroyedVisible(false);
    } else v3List();
    toast('筛选已重置：所有部位都显示',5000);
  };
  /* 6 部位 chips：3D 里唯一对玩家暴露的筛选维度 */
  $$('#tabbox .chip[data-kinds]').forEach(btn=>{
    btn.onclick=()=>{
      const k=btn.dataset.kinds;
      V3OPT.kinds[k]=!V3OPT.kinds[k];
      syncV3Chips();
      const t=T(); if(t) t.setFilter({kinds:V3OPT.kinds}); else v3List();
    };
  });
  /* 高级：渲染层 / 车体位置（交叉条件；改完按「层 × 位置」重算上面的 6 部位） */
  $$('#tabbox .chip[data-layers],#tabbox .chip[data-buckets]').forEach(btn=>{
    btn.onclick=()=>{
      const kind=btn.dataset.layers?'layers':'buckets';
      const k=btn.dataset[kind];
      V3OPT[kind][k]=!V3OPT[kind][k];
      kindsFromLayersBuckets();
      syncV3Chips();
      const t=T(); if(t) t.setFilter({[kind]:V3OPT[kind],kinds:V3OPT.kinds}); else v3List();
    };
  });
  $('#v3-dstr').onchange=e=>{V3OPT.destroyed=e.target.checked;
    const t=T(); if(t) t.setDestroyedVisible(V3OPT.destroyed); else v3List();};
  $('#v3-onlyarmor').onchange=e=>{V3OPT.onlyArmor=e.target.checked;
    const t=T(); if(t) t.setFilter({onlyArmor:V3OPT.onlyArmor}); else v3List();};
  $('#v3-op').oninput=e=>{
    V3OPT.opacity=+e.target.value;
    $('#v3-opv').textContent=Math.round(V3OPT.opacity*100)+'%';
    const t=T(); if(t) t.setOpacity(V3OPT.opacity);   // T 是"取 WT3D"的函数，不能写成 T.setOpacity
  };
  let qt=null;
  $('#v3-q').oninput=e=>{
    const v=e.target.value;
    clearTimeout(qt);
    qt=setTimeout(()=>{
      V3OPT.q=v;
      const t=T(); if(t) t.setFilter({q:v}); else v3List();
    },120);
  };
  $('#v3-xray').onchange=async e=>{
    V3OPT.xray=e.target.checked;
    await flushPendingEdits();              // 3D 面板里的马力/装甲改动先落内存，再换数据源重渲染
    V3=null; V3SEL=null; V3SHOWN=null;     // 换数据源：重新取
    renderMesh();
  };
  /* 部件列表（按部位分组）：单击=高亮，双击=高亮+缩放，「只看」=部位级隔离（只看这一块装甲）。
     用事件委托：v3List() 每次都重画 innerHTML，委托不用重新绑。 */
  const listBox=$('#v3d-list');
  if(listBox){
    listBox.addEventListener('click',ev=>{
      const only=ev.target.closest('.v3d-only');
      if(only){
        ev.preventDefault(); ev.stopPropagation();
        const k=only.dataset.only;
        ['hull','turret','mask','shield','inner','other'].forEach(x=>{V3OPT.kinds[x]=(x===k)});
        syncV3Chips();
        const t=T(); if(t) t.setFilter({kinds:V3OPT.kinds}); else v3List();
        toast('只看「'+(KIND_SHORT[k]||k)+'」：其它部位已隐藏，点「重置筛选」恢复',5000);
        return;
      }
      const row=ev.target.closest('.it');
      if(row){
        const i=+row.dataset.i; const t=T();
        if(!t) return;
        // 和 3D 画布同一套语义：点没高亮的块 → 高亮它；再点同一块 → 取消
        if(t.selectedIndex===i) t.selectSub(null); else t.selectSub(i);
      }
    });
    listBox.addEventListener('dblclick',ev=>{
      const row=ev.target.closest('.it');
      if(!row) return;
      const i=+row.dataset.i; const t=T();
      if(t){ t.selectSub(i); t.zoomToSub(i); }
    });
  }
  // 批量 ERA（3D 视图区上方，与「装甲」页签共用 BATCH_ERA）
  const eraGroups=()=>((A&&A.groups)||[]).map(g=>g.group).filter(g=>/^era_/i.test(g));
  const updEraCnt=()=>{const c=$('#v3_era_sel_cnt');if(c)c.textContent='已选 '+BATCH_ERA.size+' 个 ERA 组'};
  const bb=$('#btnV3EraBatch');
  if(bb) bb.onclick=async()=>{
    if(!BATCH_ERA.size){toast('先在「装甲」页签勾选 ERA 组（或点「全选 ERA 组」）');return}
    // KE/CE（显示值）已移除：实际防护只由「厚度」决定
    const th=$('#v3_era_th').value.trim(), hp=$('#v3_era_hp').value.trim(), sc=$('#v3_era_sc').value.trim();
    const shSel=$('#v3_era_sh'); const sh=shSel?shSel.value:'';
    if(!th&&!hp&&!sc&&sh===''){toast(I18N.t('ui.text.10700'));return}
    for(const [v,nm] of [[th,I18N.t('ui.text.10691')],[hp,I18N.t('ui.text.10693')],[sc,I18N.t('ui.text.10695')]]){
      if(v!=='' && (isNaN(Number(v)) || Number(v)<0)){ toast(nm+' '+I18N.t('ui.text.10701')); return; }
    }
    const r=await post('/api/save',{changes:[{kind:'era_batch',unit:curUnit,groups:[...BATCH_ERA],
      thickness:th||null,hp:hp||null,stopChance:sc||null,shatters:(sh===''?null:(sh==='1'))}]});
    if(r.ok){toast('已批量写入 '+r.results[0].wrote.length+' 处（内存）');appliedChanges++}
    else toast('失败：'+esc(r.results?.[0]?.error||r.error));
  };
  const ba=$('#btnV3EraAll'); if(ba) ba.onclick=()=>{eraGroups().forEach(g=>BATCH_ERA.add(g));updEraCnt()};
  const bn=$('#btnV3EraNone'); if(bn) bn.onclick=()=>{BATCH_ERA.clear();updEraCnt()};
}

export async function renderMesh(){
  const d=A;
  const wantXray=!!V3OPT.xray;
  const key=d.unit+(wantXray?'|xray':'');
  const needFetch=!V3||V3KEY!==key;
  if(needFetch){V3=null;V3SEL=null;}
  $('#tabbox').innerHTML=v3Shell();
  bindV3Shell();
  if(needFetch){
    let j=null;
    try{ j=await api('/api/mesh/'+encodeURIComponent(d.unit)+(wantXray?'?xray=1':'')); }
    catch(e){ j={error:String(e&&e.message||e)}; }
    if(!j||j.error){
      const m=$('#v3d-msg');
      if(m){
        m.style.pointerEvents='auto';
        m.innerHTML=`<div class="alert">3D 网格解码失败：${esc((j&&j.error)||'未知错误')}<br>
          <span class="hint">模型包：${esc((j&&j.model)||d.model||'?')}</span></div>`;
      }
      const p=$('#v3d-panel'); if(p) p.innerHTML='<div class="empty">解码失败，见左侧提示。</div>';
      const l=$('#v3d-list'); if(l) l.innerHTML='';
      return;
    }
    V3=j; V3KEY=key;
  }
  const st=V3.stats||{};
  // 异步解码可能耗时（直升机包 184MB），期间用户切走页签/换车 → #v3stats 已被移除。回填前先确认。
  const _vs=$('#v3stats');
  if(!_vs || tab!=='mesh' || curUnit!==d.unit) return;
  _vs.textContent=`${st.triangles} 三角形 · ${st.submeshes} 子块 · 命中 ${st.matched}`
    +` · ${V3.cached?'内存缓存':(V3.elapsedMs+' ms 解码')}`+(V3.xray?' · 含 X 光':'');
  const _vb=$('#v3-body'); if(_vb) _vb.textContent=V3OPT.showBody?'隐藏车体底图':'显示车体底图';
  let T;
  try{ T=await wait3D(); }
  catch(e){ $('#v3d-msg').innerHTML='<div class="alert">'+esc(e.message)+'</div>'; return; }
  T.onPick=(s)=>v3Select(V3.submeshes.indexOf(s));
  T.onFilter=()=>{ v3List(); };
  try{
    T.mount($('#v3d'));
    /* 画布单击语义：点中新的一块 → 高亮切过去；点空白 / 再点同一块 → 取消高亮。
       viewer3d 自己只做"点中→选中"，没有取消出口；这里在它的 pointerup 之后补上，
       并沿用同样的 4px 拖动阈值，避免拖动视角时误取消。 */
    const cvs=$('#v3d .view3d-canvas');
    if(cvs && !cvs.__wtClickBound){
      cvs.__wtClickBound=1;
      let downAt=null, selBefore=-1;
      cvs.addEventListener('pointerdown',e=>{
        if(e.button!==0){ downAt=null; return; }
        downAt={x:e.clientX,y:e.clientY}; selBefore=T.selectedIndex;
      },true);
      cvs.addEventListener('pointerup',e=>{
        if(!downAt||e.button!==0) return;
        const moved=Math.abs(e.clientX-downAt.x)>4||Math.abs(e.clientY-downAt.y)>4;
        downAt=null;
        if(moved) return;
        // 点完 selection 没变 = 点空白 or 再点同一块 → 取消高亮（本来就没高亮就什么都不做）
        if(T.selectedIndex===selBefore && selBefore>=0) T.selectSub(null);
      },true);
    }
    if(V3SHOWN!==key){
      T.show(V3);
    try{
      const _k=String((A&&A.kind)||''); 
      if(_k==='air'||_k==='helicopter'){
        T.setFilter({layers:{outer:true,hull:true,inner:true,other:true},onlyArmor:false});
        T.setBodyVisible(true);
        if(window.__WT3D_STRUCT_ON!==false && T.setStructureMode) T.setStructureMode(window.__WT3D_STRUCT_MODE||'wire');
      }
    }catch(e){}
    try{
      const bar=document.querySelector('#v3 .v3d-viewbar')||document.querySelector('.v3d-viewbar');
      if(bar && !document.getElementById('v3StructChk')){
        const lab=document.createElement('label');
        lab.style.cssText='display:flex;gap:4px;align-items:center;font-size:12px;color:var(--color-text-secondary)';
        lab.innerHTML='<span style="margin-right:2px">'+esc(I18N.t('ui.text.10882'))+'</span>'+
          '<select id="v3StructMode" style="font-size:12px">'+
          '<option value="off">'+esc(I18N.t('ui.text.10883'))+'</option>'+
          '<option value="wire" selected>'+esc(I18N.t('ui.text.10884'))+'</option>'+
          '<option value="solid">'+esc(I18N.t('ui.text.10885'))+'</option></select>';
        bar.appendChild(lab);
        const selMode=lab.querySelector('select');
        const applyMode=()=>{ const v=selMode.value; window.__WT3D_STRUCT_MODE=v; window.__WT3D_STRUCT_ON=(v!=='off');
          try{ (T.setStructureMode||T.setAirStructureMode).call(T, T.setStructureMode? v : (v!=='off')); }catch(e){} };
        selMode.onchange=applyMode;
      }
    }catch(e){}
      V3SHOWN=key;
      v3PushFilters(T);
      if(WANTPART){
        const hit=T.selectByName(WANTPART);
        if(hit>=0) V3SEL=V3.submeshes[hit];
      }
    }else{
      v3PushFilters(T);
      if(V3SEL) T.selectSub(V3.submeshes.indexOf(V3SEL));
    }
  }catch(e){
    const m=$('#v3d-msg');
    if(m){m.style.display='';m.style.pointerEvents='auto';
      m.innerHTML='<div class="alert">3D 初始化失败：'+esc(e&&e.message||e)+
        '<br><span class="hint">多半是浏览器没开 WebGL（换 Chrome/Edge，或关掉显卡加速后重开）。'+
        '装甲/弹药页签不受影响。</span></div>';}
    return;
  }
  const m=$('#v3d-msg'); if(m) m.style.display='none';
  v3List();
  v3Panel();
  if(V3.warnings&&V3.warnings.length) toast('模型提示：'+V3.warnings.map(esc).join('；'),6000);
  if((st.engine||{}).inXray&&!V3.xray) toast(esc(st.engine.note),6000);
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.wait3D = wait3D;
window.qColor = qColor;
window.layerTag = layerTag;
window.v3Legend = v3Legend;
window.v3Shell = v3Shell;
window.v3Panel = v3Panel;
window.bindV3PanelInputs = bindV3PanelInputs;
window.v3List = v3List;
window.v3Select = v3Select;
window.v3PushFilters = v3PushFilters;
window.syncV3Chips = syncV3Chips;
window.bindV3Shell = bindV3Shell;
window.renderMesh = renderMesh;
