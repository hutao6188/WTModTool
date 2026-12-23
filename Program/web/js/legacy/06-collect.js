/* ============================================================================
 * WT 改模工具 · legacy 壳：改动收集器（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/legacy/06-collect.js?v=3.9.14"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore collect-changes。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* ==================================================================== 收集 + 应用 */
function collectChanges(){
  const ch=[];
  if(!curUnit && mode!=='ammo') return ch;

  // ---- 装甲：部件级（坦克「装甲」/「3D」面板 / 舰船「装甲」共用同一套 input 属性）
  if((tab==='armor'||tab==='mesh'||tab==='ship_armor')&&A){
    const items=[], groups={};
    const keyOf=f=>({quality:'quality',class:'class',max:'max',hp:'hp'})[f]||'thickness';
    $$('#tabbox input[data-g], #tabbox select[data-g]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;              // 留空 = 不改
      const key=inp.dataset.g+'|'+inp.dataset.n;
      let it=items.find(x=>x.group+'|'+x.name===key);
      if(!it){it={group:inp.dataset.g,name:inp.dataset.n};items.push(it)}
      it[keyOf(inp.dataset.f)]=inp.value;
    });
    if(items.length) ch.push({kind:'armor',unit:curUnit,items});
    $$('#tabbox input[data-gg], #tabbox select[data-gg]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const g=inp.dataset.gg, f=inp.dataset.f;
      groups[g]=groups[g]||{kind:'armor_group',unit:curUnit,group:g};
      if(f==='class'){ if(inp.value.trim()!=='') groups[g].class=inp.value.trim(); return; }
      if(f==='max'){ if(inp.value.trim()!=='') groups[g].max=inp.value; return; }
      if(f==='hp'){ if(inp.value.trim()!=='') groups[g].hp=inp.value; return; }
      groups[g][f==='quality'?'quality':'thickness']=inp.value;
    });
    Object.values(groups).forEach(g=>ch.push(g));
    // 3D「弹药架」面板：单格 count（kind stowage_slot -- 只改这一格；整组重分配走 stowage_ammo / stowage_sync）
    $$('#tabbox input[data-stow-slot]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const parts=String(inp.dataset.stowSlot).split('|');
      if(parts.length<3) return;
      ch.push({kind:'stowage_slot',unit:curUnit,stow:parts[0],group:parts[1],slot:parts[2],count:inp.value});
    });
  }

  // ---- 飞机部件级（结构件：翼梁 spar / 钢索 control 等；airGroupsHtml/airSkinPartsHtml 的 data-ap 输入）
  {
    const per={};
    $$('#tabbox input[data-ap]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;              // 留空 = 不改
      const gk=String(inp.dataset.ap||''); if(!gk) return;
      const p=gk.split('|'); if(p.length<2) return;
      const f=String(inp.dataset.af||''); if(!f) return;
      const it=per[gk]||(per[gk]={kind:'air_part',unit:curUnit,group:p[0],name:p[1]});
      it[f]=inp.value;
    });
    Object.values(per).forEach(x=>ch.push(x));
  }

  // ---- 受击强制切断（DamageEffects，fix334）：data-de="part|mode|index"（阈值/切断/跨部件目标值）
  {
    const defx={};
    $$('#tabbox input[data-de]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const key=String(inp.dataset.de||''); if(!key) return;
      const p=key.split('|'); if(p.length<3) return;
      const k=p[0]+'|'+p[1]+'|'+p[2];
      const it=defx[k]||(defx[k]={kind:'damage_effect',unit:curUnit,part:p[0],mode:p[1],index:+p[2],op:'set'});
      if(inp.dataset.deF){                       // 阈值 damage / 切断 cut（留空 = 不改）
        if(inp.value.trim()==='') return;
        it[inp.dataset.deF]=inp.value;
      } else if(inp.dataset.deT){                // 跨部件目标值（留空 = 删除该目标键）
        it.targets=it.targets||{};
        it.targets[inp.dataset.deT]= inp.value.trim()==='' ? null : inp.value;
      }
    });
    Object.values(defx).forEach(x=>{ if(x.targets || x.damage!==undefined || x.cut!==undefined) ch.push(x); });
  }

  // ---- 复合材质成分比例（armorclasses.blk，全局）
  {
    const mix={};
    $$('#tabbox input[data-mix]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const [name,comp]=String(inp.dataset.mix||'').split('|');
      if(!name||!comp) return;
      mix[name]=mix[name]||{kind:'armorclass_mix',name,mix:{}};
      mix[name].mix[comp]=inp.value;
    });
    Object.values(mix).forEach(x=>ch.push(x));
  }

  // ---- 枪炮散布（射击精度）：炮 blk 顶层 maxDeltaAngle / maxDeltaAngleVertical（rad）
  if((tab==='ammo'&&M)||(tab==='air_ammo'&&M)||(tab==='ship_weapon'&&A)||(tab==='air_payload'&&M)){
    const gd={};
    $$('#tabbox input[data-gd]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const blk=inp.dataset.blk; if(!blk) return;
      gd[blk]=gd[blk]||{kind:'gun_dispersion',blk};
      gd[blk][inp.dataset.gd==='v'?'vertical':'horizontal']=inp.value;
    });
    Object.values(gd).forEach(x=>ch.push(x));
  }

  // ---- 发动机（只在 3D 页的「发动机」面板上：点 X 光里的 engine 网格）
  if(tab==='mesh'&&A){
    const hp=$('#v3_eng_hp'), rpm=$('#v3_eng_rpm');
    const pick=inp=>{
      if(!inp) return null;
      if(inp.value===inp.dataset.orig) return null;
      if(inp.value.trim()==='') return null;      // 留空 = 不改
      return inp.value;
    };
    const H=pick(hp), R=pick(rpm);
    if(H!==null||R!==null){
      const _e={kind:'engine',unit:curUnit};
      if(H!==null){ const _hp=hpStore(H); if(_hp!==null&&isFinite(+_hp)) _e.horsePowers=String(_hp); }
      if(R!==null) _e.maxRPM=R;
      if(Object.keys(_e).length>2) ch.push(_e);
    }
  }

  // ---- 弹药（坦克「弹药」+ 舰船「武器」+ 飞机「武器挂载」机炮 共用同一套 data-bf/data-kf/data-am 属性）
  if((tab==='ammo'&&M)||(tab==='air_ammo'&&M)||(tab==='ship_weapon'&&A&&A.shipWeapons)||(tab==='air_payload'&&M)||(tab==='air_cm'&&M)||mode==='ammo'){
    const per={};   // blk|belt|idx → {fields,shatter,hitpower,kinetic}
    const touch=(blk,belt,ci)=>per[`${blk}|${belt}|${ci}`]||(per[`${blk}|${belt}|${ci}`]={blk,belt,index:+ci});
    $$('#tabbox input[data-bf], #tabbox select[data-bf]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const t=touch(inp.dataset.blk,inp.dataset.belt,inp.dataset.ci);
      const f=inp.dataset.bf;
      if(f==='countPortion'||f==='useRealShatters'){
        t.shatter=t.shatter||{};
        t.shatter[f]= inp.dataset.bool? (inp.value==='1'||inp.value==='true') : inp.value;
      }else{
        t.fields=t.fields||{};
        t.fields[f]= inp.dataset.int? parseInt(inp.value||0) : inp.value;
      }
    });
    $$('#tabbox input[data-sg]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const t=touch(inp.dataset.blk,inp.dataset.belt,inp.dataset.ci);
      const [i,f]=inp.dataset.sg.split('|');
      t.shatter=t.shatter||{}; t.shatter.segments=t.shatter.segments||[];
      t.shatter.segments[+i]=t.shatter.segments[+i]||{};
      t.shatter.segments[+i][f]=inp.value;
    });
    $$('#tabbox input[data-hp]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const t=touch(inp.dataset.blk,inp.dataset.belt,inp.dataset.ci);
      const [k,which]=inp.dataset.hp.split('|');
      t.hitpower=t.hitpower||{};
      const arr=t.hitpower[k]=t.hitpower[k]||[null,null];
      arr[+which]=inp.value;
    });
    $$('#tabbox input[data-kf]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const t=touch(inp.dataset.blk,inp.dataset.belt,inp.dataset.ci);
      t.kinetic=t.kinetic||{}; t.kinetic[inp.dataset.kf]=inp.value;
    });
    /* 弹链当前弹数（用于丢弃「过期」的 bullet 改动）：
       DOM 是渲染时的快照；如果期间加了/删了弹（或换了单位），旧行上的 data-ci
       就会大于当前弹数 → 后端 _kind_bullet 直接报「弹序号越界」，
       而这个报错往往混在「改发动机/改别的」的批次里，用户看起来莫名其妙。 */
    const _beltLenOf=(blk,belt)=>{
      try{
        const ws=((M&&M.weapons)||[]);
        const key=String(blk||'').toLowerCase();
        const w=ws.find(x=>{
          const p=String(x.path||x.blk||'').toLowerCase();
          return p===key || p.endsWith('/'+key.replace(/^.*\//,'')) || key.endsWith('/'+p.replace(/^.*\//,''));
        });
        if(!w) return null;
        const b=(w.belts||[]).find(x=>String(x.id)===String(belt));
        return b?((b.bullets||[]).length):null;
      }catch(e){ return null; }
    };
    let _staleBullets=0;
    Object.values(per).forEach(t=>{
      const _n=_beltLenOf(t.blk,t.belt);
      if(_n!=null && (t.index<0 || t.index>=_n)){ _staleBullets++; return; }   // 过期项：丢弃
      const hp=t.hitpower?Object.entries(t.hitpower).map(([k,v])=>[k,v]):null;
      ch.push({kind:'bullet',blk:t.blk,belt:t.belt,index:t.index,fields:t.fields,
               shatter:t.shatter,kinetic:t.kinetic,hitpower:hp});
    // 弹夹
    });
    if(_staleBullets>0) toast(I18N.t('ui.text.10048',{t1:_staleBullets}),9000,true);
    const bm={};
    $$('#tabbox input[data-bm]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const k=inp.dataset.blk+'|'+inp.dataset.belt;
      bm[k]=bm[k]||{kind:'belt_mag',blk:inp.dataset.blk,belt:inp.dataset.belt};
      bm[k][inp.dataset.bm]=inp.value;
    });
    Object.values(bm).forEach(x=>{ if(x.blk){ x.unit=curUnit; x.syncWpcost=true; } ch.push(x); });
    // wpcost 备弹
    const am={};
    $$('#tabbox input[data-am]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const mod=inp.dataset.mod||inp.dataset.belt;   // mod = 真实 wpcost 改装键（b.modKey）；belt 仅兜底
      am[mod]=am[mod]||{kind:'ammo_count',unit:curUnit,mod};
      am[mod][inp.dataset.am]=inp.value;
    });
    Object.values(am).forEach(x=>ch.push(x));
    if(Object.keys(am).length) toast(I18N.t('ui.text.10938'), 9000);
    // 载具携弹量
    const wm={};
    $$('#tabbox input[data-wm]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      const k=inp.dataset.blk;
      wm[k]=wm[k]||{kind:'weapon_mag',blk:inp.dataset.blk,unit:curUnit};
      wm[k][inp.dataset.wm]=inp.value;
    });
    Object.values(wm).forEach(x=>ch.push(x));
    // 经济字段
    const ec=$$('#tabbox input[data-eco]');
    if(ec.length){
      const fields={}; const catFields={};
      ec.forEach(inp=>{ if(inp.value===inp.dataset.orig) return; if(String(inp.value).trim()==='') return;
        const k=inp.dataset.eco; const src=inp.dataset.ecoSrc;
        if(src==='cat') catFields[k]=inp.value; else fields[k]=inp.value; });
      if(Object.keys(fields).length) ch.push({kind:'vehicle_economy',unit:curUnit,fields});
      if(Object.keys(catFields).length) ch.push({kind:'vehicle_economy',unit:curUnit,fields:catFields});
    }
    // 挂架/机炮「弹数」（预设 Weapon.bullets，每挂架/每门一份）
    $$('#tabbox input[data-pb]').forEach(inp=>{
      if(String(inp.value).trim()==='') return;
      if(inp.value===inp.dataset.orig) return;
      const blk=inp.dataset.pb||'';
      if(!blk) return;
      ch.push({kind:'pylon_bullets',unit:curUnit,blk,bullets:inp.value});
    });
    // 坦克/舰船「总弹量」（载具 blk 的 commonWeapons/Weapon/bullets，按炮 blk 定位）
    const vb={};
    $$('#tabbox input[data-vb]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(String(inp.value).trim()==='') return;      // 留空 = 不改
      const k=inp.dataset.blk||'';
      vb[k]=vb[k]||{kind:'vehicle_bullets',unit:curUnit,blk:k};
      vb[k][inp.dataset.vb]=inp.value;
    });
    Object.values(vb).forEach(x=>{
      const cb=document.querySelector(`#tabbox input[data-vb-drop="${cssq(x.blk||'')}"]`);
      if(cb && cb.checked) x.dropOverrides=true;
    });
    Object.values(vb).forEach(x=>ch.push(x));
    // 待发弹药 / 弹匣容量（ammoStowages 各格 count 之和）
    $$('#tabbox input[data-stow]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(String(inp.value).trim()==='') return;
      const parts=String(inp.dataset.stow).split('|');
      if(parts.length<2) return;
      ch.push({kind:'stowage_ammo',unit:curUnit,stow:parts[0],group:parts[1],total:inp.value});
    });
    // 射速 / 装填时间（炮的 shotFreq 发/秒 + 机枪的 reloadTime 秒）
    const rl={};
    $$('#tabbox input[data-rl]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      rl[k]=rl[k]||{kind:'weapon_reload',blk:inp.dataset.blk,unit:curUnit};
      rl[k][inp.dataset.rl]=inp.value;
    });
    Object.values(rl).forEach(x=>ch.push(x));
    // 导弹/火箭专属参数（rocket 块：loadFactorMax/timeFire/dragCx/CxK/force/…）
    const rk={};
    $$('#tabbox input[data-rk], #tabbox select[data-rk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      rk[k]=rk[k]||{kind:'rocket',blk:inp.dataset.blk,fields:{}};
      rk[k].fields[inp.dataset.rk]=inp.value;
    });
    Object.values(rk).forEach(x=>ch.push(x));
    // 炸弹专属参数（bomb 块：explosiveType/explosiveMass/mass/caliber/dragCx/…）
    const bk={};
    $$('#tabbox input[data-bk], #tabbox select[data-bk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      bk[k]=bk[k]||{kind:'bomb',blk:inp.dataset.blk,fields:{}};
      bk[k].fields[inp.dataset.bk]=inp.value;
    });
    Object.values(bk).forEach(x=>ch.push(x));
    // 导引头参数（guidance 块：radarSeeker/opticalSeeker/laserSeeker 标量）
    const sk={};
    $$('#tabbox input[data-sk]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      sk[k]=sk[k]||{kind:'seeker',blk:inp.dataset.blk,fields:{}};
      sk[k].fields[inp.dataset.sk]=inp.value;
    });
    Object.values(sk).forEach(x=>ch.push(x));
    // 导引头细化（seeker_detail：按 seeker 类型分组编辑，点分路径字段）
    const sd={};
    $$('#tabbox input[data-sd], #tabbox select[data-sd]').forEach(inp=>{
      if(String(inp.value)===String(inp.dataset.orig)) return;
      if(inp.value.trim()==='') return;
      const k=inp.dataset.blk;
      sd[k]=sd[k]||{kind:'seeker_detail',blk:inp.dataset.blk,fields:{}};
      sd[k].fields[inp.dataset.sd]=inp.value;
    });
    Object.values(sd).forEach(x=>ch.push(x));
    // 挂架阻力：container 顶层 dragCx（data-rack-cx）+ 引用武器 dragCx（data-ref-cx）
    $$('#tabbox input[data-rack-cx]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      ch.push({kind:'container_dragcx',blk:inp.dataset.rackCx,value:inp.value});
    });
    $$('#tabbox input[data-ref-cx]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      ch.push({kind:'ref_weapon_dragcx',blk:inp.dataset.refCx,value:inp.value});
    // 干扰物发射器（countermeasure_*.blk 标量，同型号共享 → global）
    });
    const cm={};
    $$('#tabbox input[data-cm]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const blk=inp.dataset.cmBlk;
      cm[blk]=cm[blk]||{kind:'countermeasure',blk,fields:{}};
      const raw=inp.dataset.int? parseInt(inp.value||0) : inp.value;
      // 口径界面按 mm 显示，存储用 m → 反算（cmCalStore）
      cm[blk].fields[inp.dataset.cm]= inp.dataset.cmMm? String(cmCalStore(inp.value)) : raw;
    });
    Object.values(cm).forEach(x=>ch.push(x));
  }

  // ---- 旧格式舰船：装甲材质（全局 armorclasses.blk，复用 air_material 写路径）
  if(tab==='ship_armor'&&A&&A.oldFormat){
    const mats={};
    $$('#tabbox input[data-mat]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const m=inp.dataset.mat;
      mats[m]=mats[m]||{kind:'air_material',material:m};
      mats[m][inp.dataset.mf]=inp.value;
    });
    Object.values(mats).forEach(x=>ch.push(x));
  }

  // ---- 飞机（装甲材质 / 部件 hp / 气动 / 挂载：三个页签共用同一套 data-* 属性）
  if((tab==='air_armor'||tab==='air_aero'||tab==='air_payload'||tab==='air_cm')&&AIR){
    const parts={};
    $$('#tabbox input[data-ap]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const [g,n]=inp.dataset.ap.split('|');
      const k=g+'|'+n;
      parts[k]=parts[k]||{kind:'air_part',unit:curUnit,group:g,name:n};
      parts[k][inp.dataset.af]=inp.value;
    });
    Object.values(parts).forEach(x=>ch.push(x));
    const mats={};
    $$('#tabbox input[data-mat]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const m=inp.dataset.mat;
      mats[m]=mats[m]||{kind:'air_material',material:m};
      mats[m][inp.dataset.mf]=inp.value;
    });
    Object.values(mats).forEach(x=>ch.push(x));
    // 气动（两套方言共用 data-aa 通道；bucket 名必须与后端 wtlib._AERO_BUCKETS 一致）
    const aa={top:{},areas:{},focus:{},aerodynamics:{},stab:{},fin:{},fuselage:{},
              wing:{},wingAreas:{},wingArm:{},fusplane:{},fusplaneAreas:{},
              horstab:{},horstabAreas:{},verstab:{},verstabAreas:{},
              ailerons:{},elevator:{},rudder:{}};
    const vecGroups={};
    $$('#tabbox input[data-aa]').forEach(inp=>{
      const [b,f]=inp.dataset.aa.split('|');
      if(!aa[b]) aa[b]={};                       // 后端以后加 bucket 也不至于整条丢失
      if(inp.dataset.vec2||inp.dataset.vec3){
        (vecGroups[inp.dataset.aa]||(vecGroups[inp.dataset.aa]=[])).push(inp);
        return;
      }
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      aa[b][f]=inp.value;
    });
    Object.keys(vecGroups).forEach(k=>{
      const [b,f]=k.split('|');
      const g=vecGroups[k].slice().sort((x,y)=>(+x.dataset.vidx||0)-(+y.dataset.vidx||0));
      const arr=g.map(x=>x.value.trim());
      const changed=g.some(x=>x.value!==x.dataset.orig);
      // 向量：2 个（p2）或 3 个（p3, 如 Arm 坐标）都必须给全，缺一个就当没改
      if(changed && arr.length>=2 && arr.every(x=>x!=='')){ if(!aa[b]) aa[b]={}; aa[b][f]=arr; }
    });
    if(Object.values(aa).some(o=>Object.keys(o).length))
      ch.push({kind:'air_aero',unit:curUnit,dialect:(AIR&&AIR.aero&&AIR.aero.dialect)||null,...aa});
    // 出击油量（起飞油量）：MaxFuelMass0 + 各箱 tankN_capacity
    const fuel={kind:'air_fuel',unit:curUnit,fuel:{tanks:{}}};
    let hasFuel=false;
    $$('#tabbox input[data-fu]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      fuel.fuel.maxFuelMass0=inp.value;
      hasFuel=true;
    });
    $$('#tabbox input[data-fu-tank]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      fuel.fuel.tanks[inp.dataset.fuTank]=inp.value;
      hasFuel=true;
    });
    if(hasFuel) ch.push(fuel);
    // 挂载预设
    const pay={};
    $$('#tabbox input[data-pay]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;
      if(inp.value.trim()==='') return;
      const seg=inp.dataset.pay.split('|');
      const preset=seg[0];
      pay[preset]=pay[preset]||{kind:'payload',unit:curUnit,preset};
      if(seg[1]==='sum_weapons'){
        pay[preset].sum_weapons=pay[preset].sum_weapons||{};
        pay[preset].sum_weapons[seg[2]]=inp.value;
      }else{
        pay[preset][seg[1]]=inp.value;
      }
    });
    Object.values(pay).forEach(x=>ch.push(x));
  }

  // ---- 动力（坦克「动力」+ 飞机「动力」里共用的 pw_* 输入）
  if((tab==='power'||tab==='air_power')&&A){
    const g=id=>{const e=$('#'+id);if(!e) return null;if(String(e.value).trim()==='') return null;if(e.dataset.orig!==undefined&&e.value===e.dataset.orig) return null;return e.value;};
    const hp=g('pw_hp'),rpm=g('pw_rpm'),yaw=g('pw_yaw'),pitch=g('pw_pitch'),bul=g('pw_bul');
    const pmin=g('pw_pmin'),pmax=g('pw_pmax'),ymin=g('pw_ymin'),ymax=g('pw_ymax');
    if(hp!==null||rpm!==null){
      const _e={kind:'engine',unit:curUnit};
      if(hp!==null){ const _hp=hpStore(hp); if(_hp!==null&&isFinite(+_hp)) _e.horsePowers=String(_hp); }
      if(rpm!==null) _e.maxRPM=rpm;
      if(Object.keys(_e).length>2) ch.push(_e);
    }
    if(yaw!==null||pitch!==null||bul!==null) ch.push({kind:'turret',unit:curUnit,speedYaw:yaw,speedPitch:pitch,bullets:bul});
    if(pmin!==null||pmax!==null||ymin!==null||ymax!==null)
      ch.push({kind:'weapon_pitch',unit:curUnit,pitch:[pmin,pmax],yaw:[ymin,ymax]});
    // 炮镜倍率（data-opt="slot|key"，slot=gunner/commander，key=zoomOutFov/zoomInFov）
    const opt={gunner:{},commander:{}};
    $$('#tabbox input[data-opt]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      const [slot,key]=inp.dataset.opt.split('|');
      opt[slot]=opt[slot]||{};
      opt[slot][key]=inp.value;
    });
    if(opt.gunner.zoomOutFov||opt.gunner.zoomInFov||opt.commander.zoomOutFov||opt.commander.zoomInFov)
      ch.push({kind:'optics',unit:curUnit,gunner:opt.gunner,commander:opt.commander});
    // 传动系统（data-trans 标量 + data-trans-gear 档位）
    const tr={};
    $$('#tabbox input[data-trans]').forEach(inp=>{
      if(inp.value!==inp.dataset.orig&&inp.value.trim()!=='') tr[inp.dataset.trans]=inp.value;
    });
    const gears={};
    $$('#tabbox input[data-trans-gear]').forEach(inp=>{
      if(inp.value!==inp.dataset.orig&&inp.value.trim()!=='') gears[inp.dataset.transGear]=inp.value;
    });
    const gearArr=Object.keys(gears).map(i=>+i);
    if(Object.keys(tr).length||gearArr.length){
      const payload={kind:'transmission',unit:curUnit,...tr};
      if(gearArr.length){
        const max=Math.max(...gearArr);
        payload.gearRatios=Array.from({length:max+1},(_,i)=>gears[i]??null);
      }
      ch.push(payload);
    }
  }

  // fix353 两栖 / 水上推进（data-amph：thrust / reverseMult / vol / volnew）
  {
    const amph={};
    const jt=[...document.querySelectorAll('#tabbox input[data-amph-jet]')];
    let thChg=false, rmChg=false; const thArr=[], rmArr=[];
    jt.forEach(inp=>{
      const i=+inp.dataset.amphJet;
      if(inp.dataset.amph==='thrust'){ thArr[i]=inp.value; if(inp.value!==inp.dataset.orig) thChg=true; }
      else if(inp.dataset.amph==='reverseMult'){ rmArr[i]=inp.value; if(inp.value!==inp.dataset.orig) rmChg=true; }
    });
    if(thChg) amph.thrust=thArr;
    if(rmChg){ const v=rmArr.find(x=>x!==''&&x!=null); if(v!=null) amph.reverseMult=v; }
    const av=[...document.querySelectorAll('#tabbox input[data-amph-vol], #tabbox input[data-amph-volnew]')];
    if(av.length){
      let chg=false; av.forEach(inp=>{ if(inp.value!==inp.dataset.orig) chg=true; });
      if(chg){
        const oldV={}, newV={};
        av.forEach(inp=>{
          const k=+inp.dataset.amphK;
          if(inp.dataset.amphVolnew!=null){ (newV[inp.dataset.amphVolnew]=newV[inp.dataset.amphVolnew]||[])[k]=inp.value; }
          else { (oldV[inp.dataset.amphVol]=oldV[inp.dataset.amphVol]||[])[k]=inp.value; }
        });
        const vols=Object.keys(oldV).map(Number).sort((a,b)=>a-b).map(i=>oldV[i]);
        Object.keys(newV).map(Number).sort((a,b)=>a-b).forEach(i=>vols.push(newV[i]));
        if(vols.length) amph.volumes=vols;
      }
    }
    if(Object.keys(amph).length) ch.push({kind:'amphibious', unit:curUnit, ...amph});
  }

  // ---- 权重 BR（坦克/飞机/舰船通用，直接写 unit-catalog.json）
  if(tab==='br'&&A){
    const v=id=>{const e=$('#'+id);if(!e)return null;
      if(e.value===e.dataset.orig)return null;
      return e.value.trim()===''?null:e.value;};
    const rank=v('br_rank'), battleRating=v('br_br'),
          arcade=v('br_arcade'), realistic=v('br_realistic'), simulator=v('br_simulator');
    /* battleRatingsByMode（陆历 / 陆战全真 / 海战…）：独立字段，只提交改过的，
       形如 {army:{realistic:'11.7'}}；留空 = 不修改。后端不再拿 battleRatings 覆盖它们。 */
    const bym={};
    $$('#tabbox input[data-br-bym]').forEach(inp=>{
      if(inp.value===inp.dataset.orig) return;          // 没动
      const val=inp.value.trim();
      if(val==='') return;                               // 留空 = 不修改
      const [mode,sub]=String(inp.dataset.brBym||'').split('.');
      if(!mode||!sub) return;
      (bym[mode]=bym[mode]||{})[sub]=val;
    });
    const bymAny=Object.keys(bym).length>0;
    if(rank!==null||battleRating!==null||arcade!==null||realistic!==null||simulator!==null||bymAny){
      const payload={kind:'br',unit:curUnit,rank,battleRating,arcade,realistic,simulator};
      if(bymAny) payload.bym=bym;
      ch.push(payload);
    }
  }
  // ---- 烟雾系统（抛射 / 炮射 / 引擎烟）
  if(tab==='smoke'&&A){
    const sg={kind:'smoke_grenade',unit:curUnit}; let sgAny=false;
    $$('#tabbox input[data-sg-f]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      sg[inp.dataset.sgF]=inp.dataset.int?parseInt(inp.value||0):inp.value; sgAny=true;
    });
    if(sgAny) ch.push(sg);
    const scBy={};
    $$('#tabbox input[data-sc-f]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      const m=inp.dataset.scMod;
      scBy[m]=scBy[m]||{kind:'smoke_cannon',unit:curUnit,modName:m};
      scBy[m][inp.dataset.scF]=inp.dataset.int?parseInt(inp.value||0):inp.value;
    });
    Object.values(scBy).forEach(x=>ch.push(x));
    const se={kind:'smoke_engine',unit:curUnit}; let seAny=false;
    const en=$('#tabbox select[data-se-enable]');
    if(en){ const want=en.value==='1'; const orig=en.dataset.orig==='1';
      if(want!==orig){ se.enable=want; seAny=true; } }
    $$('#tabbox input[data-se-f]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      se[inp.dataset.seF]=inp.value; seAny=true;
    });
    if(seAny) ch.push(se);
  }

  // ---- 飞机发动机 / 质量（问题 9：已从「气动」移到「动力」页；写 flightmodels/fm/<unit>.blk）
  if(tab==='air_power'&&AIR&&AIR.engines){
    const byName={}; let any=false;
    $$('#tabbox input[data-aeng]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      const parts=String(inp.dataset.aeng).split('|');
      const nm=parts[0], f=parts[1], src=parts[2]||nm;
      byName[nm]=byName[nm]||{name:nm, srcName:src};
      byName[nm][f]=inp.value; any=true;
    });
    const mass={};
    $$('#tabbox input[data-amass]').forEach(inp=>{
      if(inp.value===inp.dataset.orig||inp.value.trim()==='') return;
      mass[inp.dataset.amass]=inp.value; any=true;
    });
    /* 高级参数组（推力基准 / 推力网格缩放 / 油量倍率 / 油耗绝对值 / 油耗倍率 / 空重）：
       留空 = 不改；非法值静默跳过（点「应用本组到内存」时会 toast 并整体拒交）。
       合法项并入同一条 air_engine change，一次提交。 */
    const ae=airEngineAdvCollect();
    (ae.engines||[]).forEach(x=>{
      const rec=byName[x.name]||(byName[x.name]={name:x.name, srcName:x.srcName||x.name});
      if(x.thrustMax0!=null) rec.thrustMax0=x.thrustMax0;
      if(x.tableThrustMult!=null) rec.tableThrustMult=x.tableThrustMult;
      any=true;
    });
    Object.assign(mass, ae.mass||{});
    if(ae.n) any=true;
    if(any){
      const payload={kind:'air_engine', unit:curUnit, engines:Object.values(byName), mass};
      // 油耗/油量是 change 顶层字段（后端 ch.get('fuelBurn')/ch.get('fuelMult')），不是塞进 engines
      if(ae.fuelMult!=null) payload.fuelMult=ae.fuelMult;
      if(ae.fuelBurn!=null) payload.fuelBurn=ae.fuelBurn;
      if(ae.fuelBurnMult!=null) payload.fuelBurnMult=ae.fuelBurnMult;
      ch.push(payload);
    }
  }

  // ---- APS 主动防御（坦克）：顶层标量 + 向量(targetSpeed/verAngles/horAngles) + 各 module 标量 ----
  // 说明：APS 面板另有「写入以上 APS 参数」按钮；这里补一条，保证点全局「保存并安装」时
  // 也不会把面板里改过的 APS 数值丢掉（此前这些 input 根本不在 collectChanges 里）。
  {
    const f={}, mods={};
    $$('#tabbox input[data-aps-f]').forEach(inp=>{
      if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
      f[inp.dataset.apsF]=parseFloat(inp.value);
    });
    $$('#tabbox .aps-mod').forEach(row=>{
      const m={};
      row.querySelectorAll('input[data-aps-mf]').forEach(inp=>{
        if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
        m[inp.dataset.apsMf]=parseFloat(inp.value);
      });
      if(Object.keys(m).length) mods[row.dataset.apsMod]=m;
    });
    const vec={};
    $$('#tabbox input[data-aps-vec]').forEach(inp=>{
      const k=inp.dataset.apsVec, i=+inp.dataset.apsIdx;
      if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
      (vec[k]=vec[k]||[null,null])[i]=parseFloat(inp.value);
    });
    for(const k in vec){
      if(vec[k][0]==null||vec[k][1]==null){ toast('APS '+k+'：下限/上限都要填'); continue; }
      if(vec[k][0]>vec[k][1]){ toast('APS '+k+'：下限不能大于上限'); continue; }
      f[k]=vec[k];
    }
    if(Object.keys(f).length||Object.keys(mods).length)
      ch.push({kind:'aps',unit:curUnit,on:true,fields:Object.assign({},f,{modules:mods})});
  }

  // ---- 最大挂载重量（WeaponSlots/maxloadMass，飞机） ----
  {
    const ll={kind:'loadout_limit',unit:curUnit}; let any=false;
    $$('#tabbox input[data-ll]').forEach(inp=>{
      if(inp.value.trim()===''||inp.value===inp.dataset.orig) return;
      ll[inp.dataset.ll]=inp.value; any=true;
    });
    if(any) ch.push(ll);
  }

    // 统一兜底：未改动/空值字段不要以 null 提交（否则后端 _set_float_checked 会报“期望数值实际 None”）
  ch.forEach(o=>{ if(o&&typeof o==='object'){ for(const k of Object.keys(o)){ if(o[k]===null||o[k]===undefined) delete o[k]; } } });
return ch;
}

/* ===== 自 /js/pages/tech.js 迁入（F2：消除页面间直接引用）===== */

/* ===== 自 /js/legacy/03-app-main.js 迁入（F2：消除页面间直接引用）===== */

/* 跨国 / 自定义副本写盘后立刻刷新「Mod 待生效」状态（顶栏徽章 + 保存按钮） */
async function refreshModsPending(){
  try{
    const st=await api('/api/status');
    if(st){ window._status=st; }
    const m=(st&&st.mods)||{};
    setModsPending(m.pending?Math.max(1,Number(m.value||m.count||0)||1):0);
    updateDirtyBadge();
  }catch(e){ /* 刷不到就等下一次轮询 */ }
}
