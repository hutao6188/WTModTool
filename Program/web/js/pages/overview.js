export /* ============================================================================
 * WT 改模工具 · 总览页（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/overview.js?v=3.9.6.1.dev"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore overview。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ===== 数据总览：只读参考，把装甲/弹药/动力/传动/炮镜等列成一张详细总表 */
function renderOverview(){
  const d=A, tr=d.transmission||{}, en=d.engine||{}, tu=d.turret||{}, opt=d.optics||{};
  const parts=d.parts||[], br=d.br||{};
  const info=`<div class="kv">
    <div><label>名称</label><div class="mono">${esc(d.name)}</div></div>
    <div><label>ID / 类型</label><div class="mono">${esc(d.unit)} · ${esc(d.kind)}</div></div>
    <div><label>模型</label><div class="mono">${esc(d.model||'—')}</div></div>
    ${br&&br.found?`<div><label>权重 BR</label><div class="mono">${num(br.battleRating)}</div></div>`:''}
    <div><label>${(window.I18N?I18N.t('ui.text.11032'):'服役年份')}</label><div class="mono">${d.year!=null?(window.I18N?I18N.t('ui.text.11030',{t1:d.year}):('服役 '+d.year+' 年')):(window.I18N?I18N.t('ui.text.11031'):'无服役年份（历史权重不参与）')}</div></div>
    <div><label>部件 / 核心装甲</label><div class="mono">${d.stats.total} / ${d.stats.coreArmor}</div></div>
  </div>`;
  const gear=tr.gearRatios||[];
  const pow=`<div class="kv">
    <div><label>马力（原始 / 游戏显示）</label><div class="mono">${num(en.horsePowers)} / ${en.horsePowers!=null?num(en.horsePowers*0.885):'—'}</div></div>
    <div><label>最高转速 RPM</label><div class="mono">${num(en.maxRPM)}</div></div>
    <div><label title="maxFwdSpeed / maxRevSpeed 是物理速度上限（封顶），不是实际极速；绝大多数车都是 75/10">前进 / 倒车速度上限 km/h</label><div class="mono">${num(tr.maxFwdSpeed)} / ${num(tr.maxRevSpeed)}</div></div>
    <div><label>车体转向 °/s</label><div class="mono">${num(tr.maxAngSpeed)}</div></div>
    <div><label>方向机 / 高低机 °/s</label><div class="mono">${num(tu.speedYaw)} / ${num(tu.speedPitch)}</div></div>
    <div><label>携弹量</label><div class="mono">${num(tu.bullets)}</div></div>
    <div><label>炮手镜 FOV（低/高）</label><div class="mono">${opt.gunner?num(opt.gunner.zoomOutFov)+' / '+num(opt.gunner.zoomInFov):'—'}</div></div>
    <div><label>车长镜 FOV（低/高）</label><div class="mono">${opt.commander?num(opt.commander.zoomOutFov)+' / '+num(opt.commander.zoomInFov):'—'}</div></div>
    ${gear.length?`<div style="grid-column:1/-1"><label>档位传动比（R=倒车 / N=空 / F=前进）</label><div class="mono">${gear.map((g,i)=>`${g<0?'R':g===0?'N':'F'}${i}=${g}`).join('　')}</div></div>`:''}
  </div>`;
  const armorRows=parts.map(p=>`<tr>
    <td class="pname">${esc(p.group)}/<b>${esc(p.name)}</b></td>
    <td>${esc(p.zoneLabel||'')}</td>
    <td>${p.thickness!=null?num(p.thickness):'—'}</td>
    <td>${p.quality!=null?num(p.quality):'—'}</td>
    <td>${esc(p.class||'—')}</td>
    <td>${p.hp!=null?num(p.hp):'—'}</td>
    <td>${p.ke!=null?num(p.ke):'—'}</td>
    <td>${p.ce!=null?num(p.ce):'—'}</td>
    <td>${p.keEra!=null?num(p.keEra):'—'}</td>
    <td>${p.ceEra!=null?num(p.ceEra):'—'}</td>
  </tr>`).join('');
  const armor=`<div class="hint">装甲部件 ${parts.length} 件（含内部件/非装甲件）。厚度 mm；质量=抗穿系数；KE/CE=动能/化学能抗穿系数；爆反 KE/CE=等效毫米。</div>
    <div style="max-height:50vh;overflow:auto"><table>
    <thead><tr><th>组 / 部件</th><th>部位</th><th>厚度mm</th><th>质量</th><th>材质</th><th>HP</th><th>KE</th><th>CE</th><th>爆反KE</th><th>爆反CE</th></tr></thead>
    <tbody>${armorRows}</tbody></table></div>`;
  let ammoRows='';
  if(M&&M.weapons){ M.weapons.forEach((w,wi)=>{
    (w.belts||[]).forEach(b=>{
      (b.bullets||[]).forEach(bl=>{
        ammoRows+=`<tr>
          <td>${wi+1}. ${esc(wname(w.path||w.blk,w.categoryCn||'武器'))}</td>
          <td>${esc(beltNameCn(b.id))}</td>
          <td>${esc(wname(bl.bulletName,bl.bulletType))}</td>
          <td>${esc(bl.bulletType||'')}</td>
          <td>${bl.mass!=null?num(bl.mass):'—'}</td>
          <td>${bl.explosiveMass!=null?num(bl.explosiveMass):'—'}</td>
          <td>${bl.speed!=null?num(bl.speed):'—'}</td>
          <td>${bl.caliber!=null?(bl.caliber*1000).toFixed(1):'—'}</td>
        </tr>`;
      });
    });
  }); }
  const ammo=ammoRows?`<div class="hint">弹药（每发一行）。口径 mm、弹速 m/s、质量/装药 kg。</div>
    <div style="max-height:50vh;overflow:auto"><table>
    <thead><tr><th>武器</th><th>弹链</th><th>弹种</th><th>弹型</th><th>弹重kg</th><th>装药kg</th><th>弹速m/s</th><th>口径mm</th></tr></thead>
    <tbody>${ammoRows}</tbody></table></div>`:'<div class="hint">该载具没有弹药数据（未读取或纯导弹挂载）</div>';
  $('#tabbox').innerHTML=`
    <div class="card"><h3>${esc(d.name)} <span class="sub">数据总览 · 只读参考（原版/当前值）</span></h3>${info}</div>
    <div class="card"><h3>动力 · 传动 · 炮塔 · 观瞄</h3>${pow}</div>
    <div class="card"><h3>装甲数据</h3>${armor}</div>
    <div class="card"><h3>弹药数据</h3>${ammo}</div>`;
  // 资源（只读）：三图 + 资料卡文字，异步补一张卡
  (async()=>{
    try{
      const a=await api('/api/assets/'+encodeURIComponent(d.unit));
      if(!a) return;
      const L=(k,dd)=>window.I18N?I18N.t('ui.text.'+k):dd;
      const im=a.images||{}, tx=a.text||{};
      const av=im.avif||{}, ic=im.ico||{}, dx=im.ddsx||{};
      const imgHtml=(img,label)=>{
        if(!img.found) return `<div class="hint">${esc(label)}：${L(11034,'未找到')}</div>`;
        if(img===av) return `<div><div class="hint">${esc(label)} · ${esc(img.source)} · ${img.bytes}B</div><img src="data:image/avif;base64,${img.b64}" style="max-width:100%;border-radius:6px"></div>`;
        if(img===ic) return `<div><div class="hint">${esc(label)} · ${esc(img.source)} · ${img.bytes}B</div><div style="width:40px;height:40px">${img.svg||''}</div></div>`;
        return '';
      };
      let dxHtml=`<div class="hint">${L(11035,'DDSx')}：${dx.found?esc(dx.source+' · '+dx.bytes+'B')+` · 头 ${esc(dx.head)} · ${esc(dx.sha256.slice(0,16))}`:L(11034,'未找到')}</div>`;
      if(dx.pngB64) dxHtml+=`<img src="data:image/png;base64,${dx.pngB64}" style="width:76px;height:68px;image-rendering:pixelated">`;
      else if(dx.found) dxHtml+=`<div class="hint">${esc(dx.note||L(11036,'暂不支持预览'))}</div>`;
      const card=document.createElement('div'); card.className='card';
      card.innerHTML=`<h3>${L(11033,'资源')} <span class="sub">${esc(d.unit)}</span></h3>
        <div style="display:flex;gap:18px;flex-wrap:wrap">${imgHtml(av,'AVIF 512×256')}${imgHtml(ic,'ICO SVG 40×40')}${dxHtml}</div>
        <div class="hint" style="margin-top:8px">event: ${esc(tx.event||L(11037,'未设置'))} · exclusiveText: ${esc(tx.exclusiveText||L(11037,'未设置'))}${tx.exclusiveText?'':'（pkg_local 无此字段）'}</div>`;
      const box=document.getElementById('tabbox'); if(box) box.appendChild(card);
    }catch(e){}
  })();
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.renderOverview = renderOverview;
