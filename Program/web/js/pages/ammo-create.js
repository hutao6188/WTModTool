import { reloadAmmoCatalog } from '/js/pages/ammo-catalog.js';

export /* ============================================================================
 * WT 改模工具 · 弹药生成弹窗（从 pages/ammo.js 拆出）（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/ammo-create.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore ammo-create。
 * ========================================================================== */

/* 以下符号自 /js/pages/ammo.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ==================================================================== 弹药页 */
/* 总备弹分配：按门设携弹量，或填该枪炮总备弹量后均分（不能整除自动上调并提示）。
   弹窗用 #dlg（屏幕正中）；结果写回 #tabbox 的 data-wm 输入，走正常「应用改动」流程。 */
function openAmmoDistributeDialog(){
  const d=M;
  if(!d||!d.weapons){ toast('先打开一架飞机/载具的弹药页'); return; }
  /* 地面车（坦克/舰船）：携弹量在载具 blk 的 commonWeapons/Weapon/bullets（data-vb 输入框）；
     飞机/直升机：weapon.bullets + 载具 blk 镜像（data-wm 输入框）。 */
  const ground=!!(d.kind!=='air'&&d.kind!=='helicopter');
  const guns=ground
    ?(d.weapons||[]).filter(w=>w.vehicleBullets!=null)
    :(d.weapons||[]).filter(w=>w.stats&&w.stats.bullets!=null);
  if(!guns.length){ toast('该载具没有可分配携弹量的枪炮'); return; }
  const inpOf=blk=>document.querySelector('#tabbox input[data-'+(ground?'vb':'wm')+'="bullets"][data-blk="'+cssq(blk||'')+'"]');
  const nm=w=>{ const b=(w.blk||'').split('/').pop().replace(/\.blk$/,''); return wname?wname(b,b):b; };
  const curVal=w=>ground?num(w.vehicleBullets):num(w.stats.bullets);
  const rows=guns.map((w,i)=>{
    const cur=inpOf(w.blk), n=Math.max(1,(w.mounts||[]).length);
    let m1=null;
    for(const b of (w.belts||[])){ for(const bl of (b.bullets||[])){ if(bl&&bl.mass!=null&&+bl.mass>0){ m1=+bl.mass; break; } } if(m1!=null) break; }
    return '<tr>'+
      '<td class="mono" title="'+esc(w.blk||'')+'">'+esc(nm(w))+'</td>'+
      '<td>×'+n+'</td>'+
      '<td class="hint">'+(m1!=null?esc(String(m1))+' kg/发':'—')+'</td>'+
      '<td><input data-ad-per="'+i+'" type="number" min="0" step="1" value="'+(cur?esc(cur.value):curVal(w))+'"></td>'+
      '<td><input data-ad-total="'+i+'" type="number" min="0" step="1" placeholder="总数"><button class="sm" data-ad-split="'+i+'">均分</button></td>'+
      '</tr>';
  }).join('');
  $('#dlg').innerHTML='<h3>'+(ground?'总弹量分配':'总备弹分配')+' <span class="badge">'+esc(d.unit||'')+'</span></h3>'+
    '<div class="hint" style="margin-bottom:var(--sp-4)">每行是一种枪炮（「×N」= 该枪炮的挂载数量）。可以直接改<b>单门携弹</b>；也可以填「总数」后点<b>均分</b>——按挂载数量平分，不能整除时自动上调到最近的整除值并提示。<br>'+
    (ground
      ?'<b style="color:var(--warn)">注意</b>：这里改的是<b>载具 blk 的 <code>commonWeapons/Weapon/bullets</code></b>（游戏里这门炮能带多少发），多门炮各改各的；弹链旁的「补给 ammoCount/maxCount」（wpcost）是改装/补给经济口径，<b>不影响携弹量</b>。'
      :'<b style="color:var(--warn)">注意</b>：这里改的是武器文件的 <code>weapon.bullets</code>（显示值）。飞机真正生效的每门备弹是载具 blk 的 <code>commonWeapons/Weapon/bullets</code>，本工具会同步写入两处。')+
    '</div>'+
    '<div style="max-height:46vh;overflow:auto"><table style="width:100%">'+
      '<thead><tr><th>枪炮</th><th>挂载</th><th title="取自武器 blk 的 bullet/mass（真实 30mm 约 0.33 kg；若显示很大说明该弹质量被改过）">单发质量</th><th>单门携弹</th><th>'+(ground?'该炮总弹量':'总备弹量')+' → 均分</th></tr></thead>'+
      '<tbody>'+rows+'</tbody></table></div>'+
    '<div class="alert info" style="margin-top:var(--sp-4)">合计：<b id="ad_sum">—</b><span id="ad_wt_box" style="margin-left:var(--sp-7)">估算携弹重量：<b id="ad_wt">—</b></span><div id="ad_warn" style="display:none;margin-top:var(--sp-2);color:var(--warn)">⚠ 携弹过重：游戏会把弹药质量计入整机重量，过多会导致无法起飞或机动严重变差。</div></div>'+
    '<div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="ad_apply">填入并返回</button></div>';
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide');
  $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  const perEl=i=>document.querySelector('[data-ad-per="'+i+'"]');
  const nOf=i=>Math.max(1,((guns[i].mounts||[]).length));
  const sum=()=>guns.reduce((a,w,i)=>a+(parseInt(perEl(i).value||0)||0)*nOf(i),0);
  // 单发质量（每发子弹的 mass，kg）→ 估算整机携弹重量，提醒「弹药过重飞不起来」
  const massOf=w=>{
    for(const b of (w.belts||[])){
      for(const bl of (b.bullets||[])){
        if(bl&&bl.mass!=null&&+bl.mass>0) return +bl.mass;
      }
    }
    return null;
  };
  const weight=()=>guns.reduce((a,w,i)=>{
    const m=massOf(w); if(!m) return a;
    return a + m*(parseInt(perEl(i).value||0)||0)*nOf(i);
  },0);
  const refresh=()=>{
    const s=$('#ad_sum'), wt=$('#ad_wt'), wn=$('#ad_warn');
    const wsum=weight();
    if(s) s.textContent=sum()+' 发';
    if(wt) wt.textContent=wsum>0?('≈ '+Math.round(wsum)+' kg'):'—';
    if(wn) wn.style.display=(!ground&&wsum>2000)?'block':'none';
  };
  $$('#dlg input[data-ad-per]').forEach(inp=>inp.addEventListener('input',refresh));
  $$('#dlg button[data-ad-split]').forEach(btn=>btn.onclick=()=>{
    const i=+btn.dataset.adSplit, n=nOf(i);
    const tInp=document.querySelector('[data-ad-total="'+i+'"]');
    const total=parseInt(tInp.value||0);
    if(!(total>0)){ toast('请先填该枪炮的总'+(ground?'弹量':'备弹量')); return; }
    const per=Math.ceil(total/n), real=per*n;
    perEl(i).value=String(per); refresh();
    const msg=$('#ad_msg');
    if(real!==total){
      const text='该数据无法整除（'+total+' ÷ '+n+'），已自动调至 '+real+'（每门 '+per+'）。';
      toast(text,8000);
      if(msg) msg.innerHTML='<b style="color:var(--warn)">'+esc(text)+'</b> 合计：<b>'+sum()+' 发</b>';
    }else if(msg){
      msg.innerHTML='已均分：每门 '+per+' 发 × '+n+' = '+real+' 发。合计：<b>'+sum()+' 发</b>';
    }
  });
  const ap=$('#ad_apply');
  if(ap) ap.onclick=()=>{
    let n=0;
    guns.forEach((w,i)=>{
      const inp=inpOf(w.blk); if(!inp) return;
      const v=perEl(i).value;
      if(v==='') return;
      inp.value=v;
      inp.classList.toggle('changed', inp.value!==inp.dataset.orig);
      n++;
    });
    closeDlg();
    toast('已填入 '+n+' 门枪炮的携弹量，点「应用改动」保存',7000);
  };
  refresh();
}

export /* 自制武器：选母体 → 常规/原子弹 → 改参数（装药/阻力/质量/长度），生成新武器并可直接挂到挂点 */
async function customWeaponDialog(){
  const d=M||{};
  const BAD=/flare|chaff|counter|cm_|ir_flare|smoke|grenade|dispenser|pod_cm/i;
  let cands=(d.weapons||[]).filter(w=>w.blk&&((w.bomb)||(w.rocket))
              &&!BAD.test(String(w.blk)+' '+String(w.name||'')));
  // 始终并入全局弹药库：外挂点可以挂任意弹药，不能只列本机原装的那些
  {
    if(!AMMO_CAT){ try{ AMMO_CAT=await api('/api/ammo-catalog'); }catch(e){ AMMO_CAT=null; } }
    if(AMMO_CAT){
      const map=new Map();
      const skipCat=new Set(['countermeasure','countermeasure_pod','container','drop_tank']);
      // 目录里「炸弹」「吊舱」是折叠组（subs），必须递归遍历，不能只看 countries
      const walk=o=>{
        if(!o||typeof o!=='object') return;
        if(Array.isArray(o)){ o.forEach(walk); return; }
        if(o.blk){
          const it=o;
          if(!map.has(it.blk) && !skipCat.has(it.category)
             && !BAD.test(String(it.stem||'')+' '+String(it.name||''))
             && (it.bomb||it.rocket)){
            map.set(it.blk,{blk:it.blk,name:it.name||it.stem||String(it.blk).split('/').pop(),category:it.category||'other'});
          }
          return;
        }
        for(const k in o) walk(o[k]);
      };
      walk(AMMO_CAT.groups||[]);
      // 合并：已有（本机）的按 blk 去重保留，其余追加
      const have=new Set(cands.map(w=>String(w.blk).toLowerCase()));
      for(const w of map.values()){
        if(!have.has(String(w.blk).toLowerCase())){ cands.push(w); have.add(String(w.blk).toLowerCase()); }
      }
      cands.sort((a,b)=>String(a.name).localeCompare(String(b.name)));
    }
    // 蛋巢（火箭巢/挂架容器）：挂架库里的一个容器产出**两种**母体候选，按 blk 去重后并存：
    //   ① 内层单发弹（老行为）：母体 = 容器引用的那枚弹 → 做「单体自制弹」（改装药/核弹化）
    //   ② 挂架本身（新）：母体 = 整个 container → 做「自制挂架」（深拷贝容器，只改
    //      引用弹 blk / 一次挂几发 bullets / 挂架阻力 dragCx，保留 mesh/emitter 等容器语义）
    // ②带 isContainer/refBlk/bullets：提交时后端 _kind_custom_weapon 的容器分支才会被走到
    //   （以前只推①、从没给候选赋 isContainer，容器分支等于死代码）。
    // 注意：挂架文件的「原地换弹」还是走单独入口 rackEditDialog（改原版挂架、同型号全局生效），
    // 和这里「复制出一个新挂架」是两回事。
    if(!RACK_LIB){ try{ RACK_LIB=await api('/api/rack-library'); }catch(e){ RACK_LIB=null; } }
    if(RACK_LIB){
      const have=new Set(cands.map(w=>String(w.blk).toLowerCase()));
      for(const g of (RACK_LIB.groups||[])){
        for(const s of (g.subs||[])){
          for(const r of (s.racks||[])){
            const inner=(r.ref&&r.ref.blk)||'';
            const base=(r.name||r.blk||'').split('/').pop().replace(/\.blk$/,'');
            // ① 内层单发弹（沿用原来的候选形状）
            if(inner && !have.has(String(inner).toLowerCase())){
              have.add(String(inner).toLowerCase());
              cands.push({blk:inner, name:base, category:'pod', podBlk:r.blk, bullets:r.bullets});
            }
            // ② 挂架本身 → 自制挂架（容器母体）
            const rb=String(r.blk||'');
            if(rb && !have.has(rb.toLowerCase())){
              have.add(rb.toLowerCase());
              cands.push({blk:rb, name:'挂架·'+base, category:'pod',
                          isContainer:true, refBlk:inner, bullets:r.bullets});
            }
          }
        }
      }
      cands.sort((a,b)=>String(a.name).localeCompare(String(b.name)));
    }
  }
  if(!cands.length){ toast('没有可选母体：弹药库还在加载，稍等再试'); return; }
  const COLS=[{id:'rocket',cn:'火箭弹',cats:['rocket']},
              {id:'bomb',cn:'炸弹',cats:['bomb','guided_bomb']},
              {id:'missile',cn:'导弹',cats:['missile_aam','missile_agm','missile_atgm','missile']},
              {id:'other',cn:'其他',cats:null}];
  const colOf=w=>{
    const c=String(w.category||'').toLowerCase();
    if(c.includes('missile')||c==='aam'||c==='atgm'||c==='agm') return 'missile';
    if(c.includes('rocket')) return 'rocket';
    if(c.includes('bomb')) return 'bomb';
    if(c.includes('pod')||c==='container') return 'other';   // 蛋巢/挂架容器 → 其他
    const s=String((w.blk||'')+' '+(w.name||'')).toLowerCase();
    if(/aim|aam|missile|sidewinder|sparrow|r-3|r_3|r-73|r_60|magic|meteor/.test(s)) return 'missile';
    if(/rocket|hvar|rp-3|rp3|r4m|rbs|snEB|tiny|wfr|ffar/.test(s)) return 'rocket';
    if(/bomb|sc250|sc500|mk_?8|fab|gbu|s-?8/.test(s)) return 'bomb';
    if(w.rocket) return 'rocket';
    if(w.bomb) return 'bomb';
    return 'other';
  };
  const inCol=(w,col)=>colOf(w)===col.id;
  let EX=[]; try{ EX=((await api('/api/explosives'))||{}).types||[]; }catch(e){ EX=[]; }
  EX.sort((a,b)=>String(a.name).localeCompare(String(b.name)));
  const slots=(d.hardpoints||[]).filter(h=>h.kind==='slot');
  // 默认「不挂载」：新建自制武器本身只该产出一个武器文件，
  // 挂到载具上是另一个动作（以前默认挂点 1 → 游戏里凭空多一个挂载/空挂载）。
  const slotOpts=(slots.length?`<option value="">不挂载（只生成武器文件）</option>`:'')
    +slots.map(h=>`<option value="${esc(String(h.index))}">挂点 ${esc(String(h.index))}</option>`).join('');
  $('#dlg').innerHTML=`<h3>自制武器</h3>
    <div class="hint">选母体 → 选模式 → 调参数。原子弹模式支持炸弹 / 火箭弹 / 导弹母体（复合挂架除外），整套换上核爆参数
      （<code>explosion_massive</code>，火箭/导弹写入 rocket 节点）；TNT 当量可自定义（留空=原版 5 kt）；装药质量与图标在原子弹模式锁定。阻力系数两种模式共用。<br>
      <b>注意：生成只是把武器文件写进游戏容器，游戏内还看不到；必须再把它挂到某个载具挂点，才会进游戏的挂载列表。</b></div>
    <div class="kv">
      <div style="grid-column:1/-1"><label>母体武器</label>
        <div style="display:flex;gap:var(--sp-4);align-items:center">
          <button class="sm" type="button" id="cw_pick_p">选择母体…</button>
          <span class="hint" id="cw_psel">未选择</span></div>
        <div id="cw_pdrawer" style="display:none;margin-top:var(--sp-4)">
          <input id="cw_pq" placeholder="搜索母体（名称/文件名）" style="width:100%;margin-bottom:var(--sp-3)">
          <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:var(--sp-5);max-height:58vh;overflow:auto;width:100%">
            ${COLS.map(c=>`<div><div class="hint" style="margin-bottom:var(--sp-2)"><b>${c.cn}</b></div><div data-cw-col="${c.id}" style="display:flex;flex-direction:column;gap:var(--sp-2)"></div></div>`).join('')}
          </div>
        </div>
      </div>
      <div><label title="新武器 id 的三重作用：① 文件名 gamedata/weapons/bombguns/<id>.blk（自动转小写）；② wpcost 账本键 = <目录>_<id>，同目录内必须唯一，重名会报「已存在」；③ 游戏内显示名取自 lang/units_weaponry.csv 的 weapons/<id>，没登记就显示空名/原始键。命名建议：只用小写字母、数字、下划线，别用空格/中文/斜杠。">新武器 id（小写字母+数字+下划线，需唯一）</label>
        <input id="cw_id" placeholder="例如 de_sc250_nuke_user"
               title="会自动转小写；同目录不能重名。游戏内名字还需要 lang 键 weapons/<id>">
        <span class="hint">会成为文件名和 wpcost 键；起好名字后建议登记语言键，否则游戏里显示空名。</span></div>
      <div><label title="显示名只用于工具与游戏内显示（可中文、可空格），不会改文件名；留空 = 显示文件名。生成时会登记进语言表 lang/units_weaponry.csv 的 weapons/&lt;id&gt;。">显示名（游戏内显示，可留空）</label>
        <input id="cw_name" placeholder="例如 我的核弹" title="可中文；留空则显示文件名（内部 id 不变）">
        <span class="hint">只影响显示，文件名/内部 id 仍是上面那个。</span></div>
      <div><label>模式</label><span style="display:flex;gap:var(--sp-6)">
        <label class="rwr-switch"><input type="radio" name="cw_mode" value="conv" checked> 常规武器</label>
        <label class="rwr-switch"><input type="radio" name="cw_mode" value="nuke"> 原子弹</label></span></div>
      <div style="grid-column:1/-1"><label>装药</label>
        <div style="display:flex;gap:var(--sp-4);align-items:center">
          <button class="sm" type="button" id="cw_pick_e">选择装药…</button>
          <span class="hint" id="cw_esel">未选择（留空=母体原装药）</span></div>
        <div id="cw_edrawer" style="display:none;margin-top:var(--sp-4)">
          <input id="cw_eq" placeholder="搜索装药名（如 rdx / tnt / okfol）" style="width:100%;margin-bottom:var(--sp-3)">
          <div id="cw_elist" style="display:flex;flex-wrap:wrap;gap:var(--sp-3);max-height:26vh;overflow:auto"></div>
        </div>
      </div>
      <div><label title="仅常规武器模式可改；原子弹模式锁定（核爆模板自带装药），要改威力请填 TNT 当量">装药质量（kg）</label><input id="cw_exm" type="number" step="0.1"></div>
      <div><label title="仅对原子弹模式生效：1～10000 kt，步长 0.1；留空 = 原版 5 kt。仅改核当量，不改核爆模板。">TNT 当量（kt，原子弹模式）</label><input id="cw_yield" type="number" min="1" max="10000" step="0.1" placeholder="留空=原版 5 kt" disabled>
        <span class="hint">仅改核当量，不改核爆模板</span></div>
      <div><label>阻力系数 dragCx</label><input id="cw_drag" type="number" step="0.01"></div>
      <div><label>质量 mass（kg，留空=母体）</label><input id="cw_mass" type="number" step="1"></div>
      <div><label>长度 length（m，留空=母体）</label><input id="cw_len" type="number" step="0.01"></div>
      <div><label title="仅常规武器模式可改；原子弹模式锁定为 bombs_heavy_nuke（核弹图标）">图标 iconType（留空=默认）</label><input id="cw_icon" list="cw_icons" placeholder="bombs_heavy_nuke">
        <datalist id="cw_icons">${['bombs_heavy_nuke','bombs_heavy','bombs_large','bombs_middle','bombs_small','bombs_special','guided_bomb_large_laser','missile_air_to_uni_large','missile_air_to_uni_middle','missile_type_b_air_to_air_midrange','nar_ap_large','nar_ap_middle','rocket_tiny','rocket_small'].map(x=>`<option value="${x}">`).join('')}</datalist></div>
      ${slotOpts?`<div><label title="选「不挂载」= 只生成武器文件，不改载具的任何挂载结构；要挂上再选具体挂点">挂到（默认只生成）</label><select id="cw_slot">${slotOpts}</select></div>`
        :`<div style="grid-column:1/-1"><span class="hint">当前没有打开载具：只生成武器文件，生成后到「挂载」页用「＋ 弹药」挂上即可。</span></div>`}
    </div>
    <div class="foot"><button class="ghost" data-close>取消</button><button class="primary" id="cw_go">生成武器文件</button></div>`;
  $('#dlg').classList.add('open'); $('#dlg').classList.remove('wide'); $('#mask').classList.add('open');
  $$('#dlg button[data-close]').forEach(b=>b.onclick=closeDlg);
  // 按钮文字跟着「挂到」变：不挂载就只叫“生成”，别让人以为顺手挂了挂点
  const syncCwGo=()=>{
    const s=$('#cw_slot'), go=$('#cw_go');
    if(go) go.textContent=(s&&s.value!=='')?'生成并挂载':'生成武器文件';
  };
  if($('#cw_slot')) $('#cw_slot').addEventListener('change',syncCwGo);
  syncCwGo();
  let selParent=null, selExp=null;
  const drawParents=()=>{
    const q=($('#cw_pq').value||'').trim().toLowerCase();
    // 原子弹模式：全弹种可选（炸弹 / 火箭弹 / 导弹 / 其他实际弹药）；只排除「复合挂架容器」本身
    // （挂架不是弹药、没有装药，核爆参数要套在挂架内的实际弹药上）
    const nukeOnly=((document.querySelector('input[name="cw_mode"]:checked')||{}).value==='nuke');
    COLS.forEach(c=>{
      const box=document.querySelector('[data-cw-col="'+c.id+'"]');
      if(!box) return;
      const items=cands.filter(w=>inCol(w,c)&&(!nukeOnly||!w.isContainer)
                       &&(!q||(String(w.name)+' '+String(w.blk)).toLowerCase().includes(q)))
                      .sort((a,b)=>String(a.name).localeCompare(String(b.name)));
      box.innerHTML=items.length?items.map(w=>{
        const stem=String(w.blk||'').split('/').pop().replace(/\.blk$/i,'');
        const label=w.name||w.cnName||stem;
        // 多个变体（us_hvar_raf / us_hvar_usaaf / …）的官方中文名都是「HVAR」，
        // 只显示中文名会变成一长串同名的「HVAR」没法选。带上文件名一起显示。
        const same=items.filter(x=>(x.name||x.cnName||'')===(w.name||w.cnName||'')).length;
        // 挂架容器候选额外标一个 ×N（一次挂几发），跟同名/同前缀的内层弹候选区分开
        const cnt=(w.isContainer&&w.bullets!=null)
          ?`<span class="hint" style="flex:none;font-size:10px;opacity:.75">×${esc(num(w.bullets))}</span>`:'';
        return `<button class="sm ${selParent&&selParent.blk===w.blk?'on':''}" data-pick-p="${esc(w.blk)}" title="${esc(w.blk)}${w.isContainer?' · 挂架容器（复制整个挂架做自制挂架）':''}" style="text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;display:flex;align-items:center;gap:var(--sp-3)">
          <span style="overflow:hidden;text-overflow:ellipsis">${esc(label)}</span>
          ${cnt}
          ${same>1?`<span class="hint" style="flex:none;font-size:10px;opacity:.75">${esc(stem)}</span>`:''}
        </button>`;
      }).join('')
        :'<span class="hint">—</span>';
    });
    $$('#cw_pdrawer button[data-pick-p]').forEach(b=>b.onclick=()=>{
      selParent=cands.find(w=>w.blk===b.dataset.pickP)||null;
      // 选中挂架容器候选时给明确提示：它复制出来的是「挂架」，不是单发弹
      $('#cw_psel').textContent=selParent
        ?('已选：'+selParent.name+(selParent.isContainer
            ?('（挂架容器：一次挂 '+(selParent.bullets==null?'母体原发数'
                :(num(selParent.bullets)+' 发'))+'）')
            :''))
        :'未选择';
      // 原子弹模式：火箭弹/导弹现在也可做母体（核爆字段直接写进 rocket 节点）；
      // 只有「复合挂架容器」不行（挂架本身不是弹药、没有装药 → 请选挂架内的实际弹药）
      const _isCont=!!(selParent && selParent.isContainer);
      const _nuke=document.querySelector('input[name="cw_mode"][value="nuke"]');
      const _conv=document.querySelector('input[name="cw_mode"][value="conv"]');
      if(_nuke){
        _nuke.disabled=_isCont;
        _nuke.title=_isCont?'复合挂架本身不是弹药（没有装药），不能做成核弹：请选挂架内的实际弹药':'';
        if(_isCont && _nuke.checked && _conv) _conv.checked=true;
      }
      // 自动给个合理的新武器 id（可再改）
      if(selParent){
        const idEl=$('#cw_id');
        if(idEl && !idEl.value.trim()){
          let stem=String(selParent.blk).split('/').pop().replace(/\.blk$/i,'').replace(/[^A-Za-z0-9_]/g,'_').toLowerCase();
          // 父本本身就是自制武器（*_user / *_user2…）时先剥掉尾部，避免越叠越长
          // （历史上堆出了 9m120_x4_left_ataka_user_user2_user_kh38 这种链式名）
          stem=stem.replace(/_user\d*$/,'').replace(/_kh38$/,'');
          const mode=(document.querySelector('input[name="cw_mode"]:checked')||{}).value;
          idEl.value=stem+(mode==='nuke'?'_nuke_user':'_user');
        }
        // 显示名：默认用母体的可读名（玩家可改/清空；清空 = 游戏里显示文件名）
        const nameEl=$('#cw_name');
        if(nameEl && !nameEl.value.trim()){
          const pn=wname(selParent.blk, prettyStem(String(selParent.blk).split('/').pop().replace(/\.blk$/i,'')));
          const md=(document.querySelector('input[name="cw_mode"]:checked')||{}).value;
          nameEl.value=pn+(md==='nuke'?'（自制核弹）':'（自制）');
        }
      }
      // 选好母体 → 自动折叠抽屉、窗口还原
      $('#cw_pdrawer').style.display='none';
      const dlg=$('#dlg');
      dlg.classList.remove('wide');
      dlg.style.width=''; dlg.style.maxWidth=''; dlg.style.maxHeight=''; dlg.style.overflow='';
      drawParents();
    });
  };
  const drawExps=()=>{
    const q=($('#cw_eq').value||'').trim().toLowerCase();
    const items=EX.filter(x=>!q||String(x.name).toLowerCase().includes(q));
    $('#cw_elist').innerHTML=items.map(x=>`<button class="sm ${selExp===x.name?'on':''}" data-pick-e="${esc(x.name)}" title="TNT 当量 ×${esc(String(x.strengthEquivalent))}">${esc(x.name)} <span class="hint">×${esc(String(x.strengthEquivalent))}</span></button>`).join('')||'<span class="hint">无匹配</span>';
    $$('#cw_elist button[data-pick-e]').forEach(b=>b.onclick=()=>{
      selExp=b.dataset.pickE;
      $('#cw_esel').textContent='已选：'+selExp;
      // 选好装药 → 自动折叠
      $('#cw_edrawer').style.display='none';
      drawExps();
    });
  };
  $('#cw_pick_p').onclick=()=>{
    const el=$('#cw_pdrawer');
    const open=el.style.display==='none';
    el.style.display=open?'':'none';
    // 选母体时把窗口放大到足够容纳四列
    const dlg=$('#dlg');
    dlg.classList.toggle('wide',open);
    dlg.style.width=open?'min(1180px,97vw)':'';
    dlg.style.maxWidth=open?'97vw':'';
    dlg.style.maxHeight=open?'92vh':'';
    dlg.style.overflow=open?'auto':'';
    if(open){
      drawParents();
      // 每列内部纵向排列、按钮撑满列宽，避免换行挤成多行
      $$('#cw_pdrawer [data-cw-col]').forEach(c=>{ c.style.minWidth='0'; });
      $$('#cw_pdrawer button[data-pick-p]').forEach(b=>{
        b.style.width='100%'; b.style.whiteSpace='nowrap'; b.style.overflow='hidden';
        b.style.textOverflow='ellipsis'; b.style.textAlign='left';
      });
    }
  };
  $('#cw_pick_e').onclick=()=>{ const el=$('#cw_edrawer'); el.style.display=el.style.display==='none'?'':'none'; drawExps(); };
  $('#cw_pq').oninput=drawParents;
  $('#cw_eq').oninput=drawExps;
  const syncMode=()=>{
    const nuke=document.querySelector('input[name="cw_mode"]:checked').value==='nuke';
    $('#cw_pick_e').disabled=nuke; $('#cw_edrawer').style.display='none';
    if(nuke) $('#cw_esel').textContent='原子弹模式：装药不可改';
    // 原子弹模式：锁定「装药质量」「图标」（防止普通弹药参数覆盖核爆模板），仅开放 TNT 当量
    const _exm=$('#cw_exm'), _icon=$('#cw_icon'), _yel=$('#cw_yield');
    if(_exm) _exm.disabled=nuke;
    if(_icon) _icon.disabled=nuke;
    if(_yel) _yel.disabled=!nuke;
    // 原子弹模式：复合挂架容器不能做母体 → 已选的容器清掉并提示；炸弹/火箭/导弹等实际弹药都可选
    if(nuke && selParent && selParent.isContainer){
      selParent=null;
      $('#cw_psel').textContent='未选择（复合挂架不是弹药，请选挂架内的实际弹药）';
    }
    drawParents();
  };
  $$('#dlg input[name="cw_mode"]').forEach(r=>r.onchange=syncMode);
  syncMode();   // 初始状态：常规模式 → TNT 当量禁用；原子弹模式才启用
  $('#cw_go').onclick=async()=>{
    if(!selParent){ toast('先选母体武器'); return; }
    const id=($('#cw_id').value||'').trim();
    if(!id){ toast('填新武器 id'); return; }
    // 挂架母体只做常规（容器没装药，核爆参数得套在弹上）
    const isC=!!selParent.isContainer;
    const mode=isC ? 'conv' : document.querySelector('input[name="cw_mode"]:checked').value;
    const fields={};
    if(selExp && mode!=='nuke') fields.explosiveType=selExp;
    ['cw_exm|explosiveMass','cw_drag|dragCx','cw_mass|mass','cw_len|length'].forEach(p=>{
      const [el,k]=p.split('|'); const v=$('#'+el).value;
      // 原子弹模式：装药质量锁定（不传，避免覆盖核弹模板）；质量/长度/阻力仍可传（母体外形参数）
      if(v!=='' && !(mode==='nuke' && k==='explosiveMass')) fields[k]=v;
    });
    // 原子弹模式：图标锁定（后端强制 bombs_heavy_nuke），不传用户填的 iconType
    if(mode!=='nuke' && ($('#cw_icon').value||'').trim()) fields.iconType=$('#cw_icon').value.trim();
    // 原子弹模式：TNT 当量（kt，1～10000；留空=原版 5 kt）。数值/范围由后端校验并给中文报错
    if(mode==='nuke'){
      const _yv=String(($('#cw_yield')&&$('#cw_yield').value)||'').trim();
      if(_yv!=='') fields.yield=_yv;
    }
    // 挂架母体：把「引用哪枚弹 / 一次挂几发」一起传下去（后端复制整个 container，保留 container 语义）
    const _dispName=($('#cw_name')&&$('#cw_name').value||'').trim();
    const _payload={kind:'custom_weapon',unit:curUnit,blk:selParent.blk,newId:id,mode,fields};
    if(_dispName) _payload.label=_dispName;      // 显示名（文件名/id 不变）
    if(isC){ _payload.refBlk=selParent.refBlk||''; _payload.bullets=selParent.bullets; }
    const j=await post('/api/save',{changes:[_payload]});
    const r=(j.results||[])[0]||{};
    if(!j.ok||!r.ok){ toast('生成失败：'+esc(r.error||''),9000); return; }
    appliedChanges++;
    const slotEl=$('#cw_slot');
    const slot=slotEl?slotEl.value:'';
    let mounted=false, mountedGroup='';
    if(slot!==''){
      const j2=await post('/api/save',{changes:[{kind:'hardpoint_add_ammo',unit:curUnit,blk:r.newRel,newId:id+'_mount',slotIndex:+slot}]});
      const r2=(j2.results||[])[0]||{};
      if(!j2.ok||!r2.ok){
        closeDlg();
        toast('武器已写入容器，但挂载失败：'+esc(r2.error||'')
          +'　→ 游戏内还看不到；请到「挂载」页用「＋ 弹药」重试',12000);
        return;
      }
      // v3.8.2：hardpoint_add_ammo 只往挂点塞 slot 级 WeaponPreset，不写任何「预设编组」——
      // 不补这一条的话综合图那个格子还是空的、游戏里也选不到这一发。
      // 目标编组取本车默认/第一个预设编组；M 不是本车数据时现拉一次 /api/ammo/<unit>。
      let _mM=M;
      if(!_mM || (_mM.unit && String(_mM.unit)!==String(curUnit))){
        try{ _mM=await api('/api/ammo/'+encodeURIComponent(curUnit)); }catch(e){ _mM=null; }
      }
      const _grp=(_mM&&_mM.hardpoints||[]).find(h=>h.kind==='preset');
      const groupName=_grp?_grp.name:'';
      let groupWritten='';
      if(groupName && r2.presetName){
        try{
          const j3=await post('/api/save',{changes:[{kind:'preset_group_set_ammo',unit:curUnit,name:groupName,
            ammo:r2.newBlk||r.newRel, slot:+slot, preset:r2.presetName, delta:1}]});
          const r3=(j3.results||[])[0]||{};
          if(j3.ok && r3.ok!==false) groupWritten=groupName;
          else toast('已挂到挂点，但写进编组失败：'+esc(r3.error||j3.error||'未知原因'),14000,true);
        }catch(e){ toast('写进编组异常：'+esc((e&&e.message)||e),12000,true); }
      }
      mounted=true;
      mountedGroup=groupWritten;
    }
    closeDlg();
    // 新武器/挂载都改了 wpcost 或容器 → 立刻清缓存并重拉（否则列表不出现新武器）
    await reloadAmmoCatalog();
    if(mounted){
      if(mountedGroup){
        toast(`已生成 ${esc(id)} 并挂到挂点 ${esc(String(slot))}，且已写入编组 <b>${esc(mountedGroup)}</b>（游戏内可见）`
          +`　·　此改动仅在单位 ${esc(unitTag(curUnit))} 上生效；记得点「保存并安装」`,12000);
      }else{
        toast(`已生成 ${esc(id)} 并挂到挂点 ${esc(String(slot))}，但<b>还没写进预设编组</b>：`
          +`还需到「挂载」页展开编组明细，点「添加」把它加进编组（否则综合图该格为空、游戏里也选不到）`
          +`　·　此改动仅在单位 ${esc(unitTag(curUnit))} 上生效；记得点「保存并安装」`,14000);
      }
    }else{
      toast(`已生成 ${esc(id)} —— 已写入游戏容器，但<b>还没挂到任何挂点，游戏内看不到</b>。`
        +`<b>目前它不属于任何载具</b>：请到「挂载」页用「＋ 弹药」把它加到具体某台车的挂点上，再点「保存并安装」`,14000);
    }
  };
}

export /* ---- 添加弹药（AP/HE 分类抽屉，从全局弹药库按 bulletType 拉取） */
function addAmmoDialog(){
  const d=M;
  const targets=[];
  (d.weapons||[]).forEach((w,wi)=>{
    if(!w.exists) return;
    (w.belts||[]).forEach(b=>{
      targets.push({blk:w.path||w.blk, belt:b.id, label:`炮 ${wi+1} · ${b.id}（${b.bullets.length} 发）`});
    });
  });
  if(!targets.length){ toast('本车没有可用的炮/弹链'); return; }
  $('#dlg').innerHTML=`<h3>添加弹药 · 按弹种分类（AP / HE）</h3>
    <div class="alert info">从<b>全局弹药库</b>（aces 全部炮文件按 bulletType 分类）点选原版弹 → 复制改名挂到<b>本车某门炮的弹链</b>；
      也可点子类的「自定义」自由编辑字段（弹速/装药/后坐力/破片…）。全部只进内存，装机才落盘。</div>
    <div class="addammo-target">
      <div><label>挂到哪门炮的哪条弹链</label><select id="aa_target" style="width:100%">${targets.map((t,i)=>`<option value="${i}">${esc(t.label)}</option>`).join('')}</select></div>
      <div><label>搜索弹名 / 弹种</label><input id="aa_q" style="width:100%" placeholder="如 100mm_br_412d / apfsds"></div>
      <div style="grid-column:1/-1"><label class="rwr-switch"><input type="checkbox" id="aa_reg" checked>
        ${esc(I18N.t('ui.text.10600'))}</label>
        <span class="hint">${esc(I18N.t('ui.text.10601'))}</span></div>
    </div>
    <div id="aa_groups"><div class="hint">正在同步数据中…（首次需解析游戏数据，之后秒开）</div></div>
    <div id="aa_editor"></div>
    <div class="foot"><button class="ghost" data-close>取消</button>
      <button class="primary" id="aa_go" disabled>复制并挂载</button></div>`;
  $('#dlg').classList.add('open');$('#dlg').classList.add('wide');$('#mask').classList.add('open');

  const state={lib:null, sel:null};
  const goBtn=$('#aa_go');
  const rd=(id)=>{const e=$('#'+id);return e&&String(e.value).trim()!==''?e.value.trim():undefined};

  function renderEditor(){
    const s=state.sel;
    const lib=state.lib;
    const btOpts=(lib&&lib.bulletTypes)?Object.keys(lib.bulletTypes).sort()
      .map(v=>`<option value="${esc(v)}"${s&&s.bulletType===v?' selected':''}>${esc(v)}</option>`).join(''):'';
    $('#aa_editor').innerHTML = s ? `<div class="belt">
      <div class="bh"><span class="id">${esc(wname(s.name,'（自定义）'))}</span>
        <span class="tag">${esc(s.bulletType)}</span><span class="tag ok">${esc(s.sub)}</span>
        <span class="hint">${s.caliber!=null?('口径 '+num(s.caliber)+' · '):''}弹速 ${num(s.speed)} · 装药 ${num(s.explosiveMass)}</span></div>
      <div class="bb"><div class="kv">
        <div style="grid-column:1/-1"><label>新 id（留空=原名_user）</label><input id="aa_id" style="width:100%" value="${esc(s.name? s.name+'_user':'')}"></div>
        <div><label>显示名（中文）</label><input id="aa_label" style="width:100%"></div>
        <div><label>短名</label><input id="aa_short" style="width:100%"></div>
        <div><label>弹种 bulletType</label><select id="aa_bt" style="width:100%">${btOpts}</select></div>
        <div><label>弹速 speed</label><input id="aa_speed" value="${num(s.speed)}"></div>
        <div><label>装药 explosiveMass</label><input id="aa_expl" value="${num(s.explosiveMass)}"></div>
        <div><label>弹重 mass</label><input id="aa_mass" value="${num(s.mass)}"></div>
        <div><label>口径 caliber</label><input id="aa_cal" value="${num(s.caliber)}"></div>
        <div><label>后坐力倍率 recoilMultiplier</label><input id="aa_recoil" placeholder="留空不改"></div>
        <div><label>阻力 Cx</label><input id="aa_cx" placeholder="留空不改"></div>
        <div><label>最大射程 maxDistance</label><input id="aa_dist" placeholder="留空不改"></div>
        <div><label>爆炸半径 explosionPatchRadius</label><input id="aa_patch" placeholder="留空不改"></div>
        <div><label>毁伤半径 rendinstDamageRadius</label><input id="aa_rend" placeholder="留空不改"></div>
        <div><label>子弹数 bulletCount</label><input id="aa_cnt" placeholder="留空不改"></div>
        <div><label>破片 countPortion</label><input id="aa_cp" placeholder="留空不改"></div>
        <div><label>真实破片 useRealShatters</label><select id="aa_urs"><option value="">不改</option><option value="1">开</option><option value="0">关</option></select></div>
      </div>
      <div class="hint">「能量密度」不是弹的单字段——装药威力在「装药能量密度（全局）」里改 explosive.blk；
        这里改装药 explosiveMass 即等效提升单发威力。留空字段 = 沿用原版弹的值。</div></div></div>`
      : `<div class="hint">在上面抽屉里点选一个原版弹，或点某个子类的「自定义」。</div>`;
    goBtn.disabled=!s;
  }

  api('/api/ammo-library').then(lib=>{
    state.lib=lib;
    /* 知识库结论（docs/经验/弹药系统审计.md L529「添加弹药抽屉显示弹药库为空」）：
       降级返回是 `ok:false` + 仍带 groups（stale/内存包透传），以前只判 `lib.error` 就直接 return，
       结果抽屉显示"弹药库为空"。现在：有 groups 就照常渲染（顶部加降级提示），
       只有真的没有 data 时才显示错误。 */
    const _libDegraded = (lib.ok === false) || !!lib.stale;
    if(lib.error && !(lib.groups && lib.groups.length)){
      setHtml('#aa_groups','<div class="alert">'+esc(lib.error)+'</div>'); return;
    }
    if(lib.groups && lib.groups.length && _libDegraded){
      setHtml('#aa_groups','<div class="warnbar">全局弹药库降级读取（'+
        esc(lib.stale || lib.note || '数据可能不是最新')+'），仍可继续选弹。</div>');
    }
    /* 分批渲染：全局弹药库有 2700+ 发弹，一次性画全部 chip 会卡住主线程几百毫秒。
       每个子类先画前 40 个，其余点「显示更多」再按帧追加（追加的 chip 由 #aa_groups 上的
       事件委托处理，不用逐个绑 onclick）。 */
    const PAGE=40;
    const chip=(s)=>`<button class="chip amchip" data-shell="${esc(JSON.stringify(s))}">${
      s.bulletType?`<img class="hp-ico" src="/api/ammoicon/${encodeURIComponent(s.bulletType)}" loading="lazy" alt="" title="${esc(s.bulletType)}">`:''}${
      esc(wname(s.name,s.name))}</button>`;
    const groups=(lib.groups||[]).map(g=>{
      const subs=(g.subs||[]).map(sub=>{
        const all=sub.shells||[];
        const first=all.slice(0,PAGE);
        const rest=all.length-first.length;
        const more=rest?`<button class="sm ghost ammore" data-ammore="${esc(sub.id)}">显示更多（还有 ${rest} 种）</button>`:'';
        return `<details class="ammo-sub"><summary><span>${esc(sub.cn)}</span><span class="cnt">${sub.count} 种</span></summary>
          <div class="ammo-shells">${first.map(chip).join('')||'<span class="hint">（无）</span>'}${more}</div>
          <button class="sm ghost amcustom" data-sub="${esc(sub.id)}">＋ 自定义（以第一发为模板）</button>
        </details>`;
      }).join('');
      return `<details class="ammo-drawer ${esc(g.id)}" ${g.id!=='other'?'open':''}>
        <summary>${esc(g.cn)} <span class="cnt">${(g.subs||[]).reduce((a,s)=>a+s.count,0)} 种</span></summary>
        <div class="ammo-subs">${subs}</div></details>`;
    }).join('');
    const boxG=$('#aa_groups');
    boxG.innerHTML=groups||'<div class="hint">弹药库为空</div>';
    const subById=(id)=>{
      for(const g of (lib.groups||[])) for(const s of (g.subs||[])) if(s.id===id) return s;
      return null;
    };
    // 事件委托：点 chip 选中 / 点「显示更多」追加 / 点「自定义」
    boxG.onclick=async (e)=>{
      const more=e.target.closest('.ammore');
      if(more){
        e.preventDefault(); e.stopPropagation();
        const sub=subById(more.dataset.ammore);
        if(!sub){ more.remove(); return; }
        more.disabled=true;
        const wrap=more.parentElement;
        const all=sub.shells||[];
        const shown=wrap.querySelectorAll('.amchip').length;
        const rest=all.slice(shown);
        const CHUNK=160;
        let i=0;
        const step=()=>{
          const html=rest.slice(i,i+CHUNK).map(chip).join('');
          more.insertAdjacentHTML('beforebegin',html);
          i+=CHUNK;
          if(i<rest.length) requestAnimationFrame(step);
          else more.remove();
        };
        requestAnimationFrame(step);
        return;
      }
      const custom=e.target.closest('.amcustom');
      if(custom){
        e.preventDefault(); e.stopPropagation();
        const sub=subById(custom.dataset.sub);
        const tpl=sub&&sub.shells&&sub.shells[0];
        if(!tpl){toast('该子类没有可复制的模板');return}
        state.sel=JSON.parse(JSON.stringify(tpl)); state.sel.name='';
        $$('#aa_groups .amchip').forEach(x=>x.classList.remove('on'));
        renderEditor();
        return;
      }
      const b=e.target.closest('.amchip');
      if(b){
        state.sel=JSON.parse(b.dataset.shell);
        $$('#aa_groups .amchip').forEach(x=>x.classList.toggle('on',x===b));
        renderEditor();
      }
    };
  }).catch(e=>{setHtml('#aa_groups','<div class="alert">弹药库读取失败：'+esc(e.message||e)+'</div>')});

  $('#aa_q').oninput=()=>{
    const q=$('#aa_q').value.trim().toLowerCase();
    $$('#aa_groups .amchip').forEach(b=>{b.style.display=(!q||b.dataset.shell.toLowerCase().includes(q))?'':'none'});
  };

  goBtn.onclick=async()=>{
    const s=state.sel; if(!s){toast('先选一个弹种');return}
    const t=targets[+$('#aa_target').value]; if(!t){toast('先选目标弹链');return}
    const fields={};
    [['aa_speed','speed'],['aa_expl','explosiveMass'],['aa_mass','mass'],['aa_cal','caliber'],
     ['aa_recoil','recoilMultiplier'],['aa_cx','Cx'],['aa_dist','maxDistance'],
     ['aa_patch','explosionPatchRadius'],['aa_rend','rendinstDamageRadius']]
      .forEach(([id,k])=>{const v=rd(id); if(v!==undefined) fields[k]=v});
    const shatter={};
    const cp=rd('aa_cp'); if(cp!==undefined) shatter.countPortion=cp;
    const urs=rd('aa_urs'); if(urs==='1') shatter.useRealShatters=true; else if(urs==='0') shatter.useRealShatters=false;
    const _regBox=$('#aa_reg');
    const ch={kind:'bullet_add',unit:curUnit,blk:t.blk,belt:t.belt,
      sourceBlk:s.blk,sourceBelt:s.belt,sourceIndex:s.index,
      newId:rd('aa_id'),label:rd('aa_label'),short:rd('aa_short'),
      bulletType:rd('aa_bt'),fields,bulletCount:rd('aa_cnt'),shatter,
      // 默认勾选：同时把这条弹登记进**本车** wpcost（否则游戏里改装/弹药页选不到）
      registerWpcost: !!(_regBox && _regBox.checked)};
    const j=await post('/api/save',{changes:[ch]}); closeDlg();
    if(j.ok){
      const r=j.results[0];
      const _wr=r.wpcostRegister;
      let _msg='已挂载 '+esc(r.newId||'')+' → '+esc(r.blk||'')+'/'+esc(r.belt||'')+'　lang: '+esc((r.lang?.keys||[]).join(', '));
      if(_wr){
        if(_wr.ok!==false) _msg+='　·　'+I18N.t('ui.text.10604');
        else _msg+='　·　'+I18N.t('ui.text.10605',{t1:esc(_wr.error||'')});
      }
      toast(_msg,12000);
      await reloadAmmo();
    }
    else toast('失败：'+esc(j.results?.[0]?.error||j.error));
  };
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.openAmmoDistributeDialog = openAmmoDistributeDialog;
window.customWeaponDialog = customWeaponDialog;
window.addAmmoDialog = addAmmoDialog;
