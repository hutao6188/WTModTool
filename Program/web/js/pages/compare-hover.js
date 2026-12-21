import { cmpNum, cmpN, cmpNiceMax, cmpPenAt } from '/js/pages/compare-data.js';

export /* ============================================================================
 * WT 改模工具 · 弹道对比器 · 悬停联动（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/compare-hover.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore compare-hover。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

function bindCmpChartHover(){
  $$('#cmp_body .cmp-chart[data-cmp-chart-idx]').forEach(el=>{
    if(el.dataset.cmpChartBound) return;
    el.dataset.cmpChartBound='1';
    const data=CMP_CHARTS[+el.dataset.cmpChartIdx];
    const svg=el.querySelector('svg'), tip=el.querySelector('.cmp-chart-tip');
    if(!data||!svg||!tip) return;
    const series=data.series||[];
    const opt=data.opt||{};
    const W=data.w||opt.w||720, H=data.h||opt.h||220;
    const ml=52, mr=14, mt=14, mb=38;                 // 与 cmpLineSvg 一致
    const pw=W-ml-mr, ph=H-mt-mb;
    const xmax=opt.xmax>0?opt.xmax:1;
    let ymax=0;
    for(const s of series) for(const p of s.pts||[]) if(p.y>ymax) ymax=p.y;
    ymax=cmpNiceMax(ymax);
    if(!(ymax>0)) return;
    const X=v=>ml+(Math.max(0,Math.min(xmax,v))/xmax)*pw;
    const Y=v=>mt+ph-(Math.max(0,Math.min(ymax,v))/ymax)*ph;
    const guide=document.createElementNS('http://www.w3.org/2000/svg','g');
    guide.setAttribute('pointer-events','none');
    svg.appendChild(guide);
    const interp=(pts,x)=>{
      const ps=(pts||[]).slice().sort((a,b)=>a.x-b.x);
      if(!ps.length) return null;
      if(x<=ps[0].x) return ps[0].y;
      if(x>=ps[ps.length-1].x) return ps[ps.length-1].y;
      for(let i=1;i<ps.length;i++){
        if(x<=ps[i].x){
          const a0=ps[i-1],a1=ps[i];
          const t=(x-a0.x)/((a1.x-a0.x)||1);
          return a0.y+(a1.y-a0.y)*t;
        }
      }
      return null;
    };
    const move=ev=>{
      const r=svg.getBoundingClientRect();
      if(!r.width||!r.height) return;
      const mx=(ev.clientX-r.left)*W/r.width;
      if(mx<ml-2||mx>W-mr+2){ tip.style.display='none'; guide.innerHTML=''; return; }
      const xv=Math.max(0,Math.min(xmax,(mx-ml)/pw*xmax));
      const gx=X(xv);
      const rows=series.map(s=>({label:s.label,color:s.color,y:interp(s.pts,xv)}));
      guide.innerHTML='<line x1="'+gx.toFixed(1)+'" y1="'+mt+'" x2="'+gx.toFixed(1)+'" y2="'+(mt+ph)+
        '" stroke="var(--viz-red)" stroke-opacity=".75" stroke-dasharray="4 3"/>';
      rows.forEach(rw=>{
        if(rw.y==null) return;
        const c=document.createElementNS('http://www.w3.org/2000/svg','circle');
        c.setAttribute('cx',gx.toFixed(1)); c.setAttribute('cy',Y(rw.y).toFixed(1));
        c.setAttribute('r','2.8'); c.setAttribute('fill',rw.color||'var(--viz-blue)');
        c.setAttribute('stroke','var(--viz-white)'); c.setAttribute('stroke-width','1');
        guide.appendChild(c);
      });
      tip.innerHTML='<b>'+esc(data.title||'')+'</b><br>'+
        esc(opt.xlabel||'x')+' <b>'+cmpN(xv, xmax<10?2:(xmax<100?1:0))+'</b><br>'+
        rows.map(rw=>'<span style="color:'+(rw.color||'var(--viz-blue)')+'">●</span> '+esc(rw.label)+
          '：<b>'+(rw.y==null?'—':cmpN(rw.y,2))+'</b>'+(opt.ylabel?(' '+esc(opt.ylabel)):'')).join('<br>');
      const wr=el.getBoundingClientRect();
      const tw=tip.offsetWidth||240;
      let lx=(ev.clientX-wr.left)+14;
      if(lx+tw>wr.width-4) lx=Math.max(4,(ev.clientX-wr.left)-tw-14);
      tip.style.left=lx+'px';
      tip.style.top=Math.max(4,(ev.clientY-wr.top)-8)+'px';
      tip.style.display='block';
    };
    svg.addEventListener('mousemove',move);
    svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; guide.innerHTML=''; });
  });
}

export function bindCmpLineDiffHover(){
  $$('#cmp_body .cmp-chart[data-cmp-lindiff]').forEach(el=>{
    if(el.dataset.cmpLineDiffBound) return;
    el.dataset.cmpLineDiffBound='1';
    const data=CMP_LINEDIFFS[+el.dataset.cmpLindiff];
    const svg=el.querySelector('svg'), tip=el.querySelector('.cmp-chart-tip');
    if(!data||!svg||!tip) return;
    const W=cmpNum(el.dataset.w)||720, H=cmpNum(el.dataset.h)||150;
    const ml=cmpNum(el.dataset.ml)||52, mr=cmpNum(el.dataset.mr)||14;
    const mt=cmpNum(el.dataset.mt)||14, mb=cmpNum(el.dataset.mb)||32;
    const ymax=cmpNum(el.dataset.ymax)||1;
    const xmax=data.xmax>0?data.xmax:1;
    const pw=W-ml-mr, ph=H-mt-mb;
    const X=v=>ml+(Math.max(0,Math.min(xmax,v))/xmax)*pw;
    const Y=v=>mt+ph/2-(v/ymax)*(ph/2);
    const interp=(pts,x)=>{
      const ps=(pts||[]).slice().sort((a,b)=>a.x-b.x);
      if(!ps.length) return null;
      if(x<=ps[0].x) return ps[0].y;
      if(x>=ps[ps.length-1].x) return ps[ps.length-1].y;
      for(let i=1;i<ps.length;i++){
        if(x<=ps[i].x){
          const a0=ps[i-1],a1=ps[i];
          const t=(x-a0.x)/((a1.x-a0.x)||1);
          return a0.y+(a1.y-a0.y)*t;
        }
      }
      return null;
    };
    const guide=document.createElementNS('http://www.w3.org/2000/svg','g');
    guide.setAttribute('pointer-events','none');
    svg.appendChild(guide);
    const move=ev=>{
      const r=svg.getBoundingClientRect();
      if(!r.width||!r.height) return;
      const mx=(ev.clientX-r.left)*W/r.width;
      if(mx<ml-2||mx>W-mr+2){ tip.style.display='none'; guide.innerHTML=''; return; }
      const xv=Math.max(0,Math.min(xmax,(mx-ml)/pw*xmax));
      const a=interp(data.series[0].pts,xv), b=interp(data.series[1].pts,xv);
      if(a==null||b==null){ tip.style.display='none'; return; }
      const dv=a-b;
      const gx=X(xv);
      guide.innerHTML='<line x1="'+gx.toFixed(1)+'" y1="'+mt+'" x2="'+gx.toFixed(1)+'" y2="'+(mt+ph)+
        '" stroke="var(--viz-red)" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
        '<circle cx="'+gx.toFixed(1)+'" cy="'+Y(dv).toFixed(1)+'" r="2.8" fill="var(--viz-purple)" stroke="var(--viz-white)" stroke-width="1"/>';
      const pct=(b!==0)?(dv/Math.abs(b)*100):null;
      const xl=(data.opt&&data.opt.xlabel)||'x';
      const yl=(data.opt&&data.opt.ylabel)||'';
      tip.innerHTML='<b>'+esc(data.title)+' · A − B</b><br>'+esc(xl)+' '+cmpN(xv,xmax<10?2:(xmax<100?1:0))+'<br>'+
        '<span style="color:var(--viz-blue)">●</span> A '+esc(data.series[0].label)+'：<b>'+cmpN(a,2)+'</b>'+(yl?(' '+esc(yl)):'')+'<br>'+
        '<span style="color:var(--viz-orange)">●</span> B '+esc(data.series[1].label)+'：<b>'+cmpN(b,2)+'</b>'+(yl?(' '+esc(yl)):'')+'<br>'+
        '差值 <b>'+cmpN(dv,2)+'</b>'+(pct!=null?('（相对 B '+(pct>=0?'+':'')+cmpN(pct,1)+'%）'):'')+
        (dv>0?'<br>该点 <b>A 更大</b>':(dv<0?'<br>该点 <b>B 更大</b>':'<br>两者相同'));
      const wr=el.getBoundingClientRect();
      const tw=tip.offsetWidth||240;
      let lx=(ev.clientX-wr.left)+14;
      if(lx+tw>wr.width-4) lx=Math.max(4,(ev.clientX-wr.left)-tw-14);
      tip.style.left=lx+'px';
      tip.style.top=Math.max(4,(ev.clientY-wr.top)-8)+'px';
      tip.style.display='block';
    };
    svg.addEventListener('mousemove',move);
    svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; guide.innerHTML=''; });
  });
}

export function bindCmpKlineHover(){
  const el=document.querySelector('#cmp_body .cmp-chart[data-cmp-kline]');
  if(!el||el.dataset.cmpKlineBound) return;
  const k=CMP_KLINE;
  const svg=el.querySelector('svg'), tip=el.querySelector('.cmp-chart-tip');
  if(!k||!svg||!tip) return;
  el.dataset.cmpKlineBound='1';
  const W=k.W, H=k.H, ml=k.ml, mr=k.mr, mt=k.mt, mb=k.mb;
  const pw=W-ml-mr, ph=H-mt-mb;
  const slot=pw/10;                              // 0..90° 每 10° 一组
  const ymax=k.ymax||1;
  const phY=v=>mt+ph-(Math.max(0,Math.min(ymax,v))/ymax)*ph;
  const guide=document.createElementNS('http://www.w3.org/2000/svg','g');
  guide.setAttribute('pointer-events','none');
  svg.appendChild(guide);
  const move=ev=>{
    const r=svg.getBoundingClientRect();
    if(!r.width||!r.height) return;
    const mx=(ev.clientX-r.left)*W/r.width;
    if(mx<ml-2||mx>W-mr+2){ tip.style.display='none'; guide.innerHTML=''; return; }
    const a0=Math.max(0,Math.min(90,(mx-ml)/pw*90));
    const i=Math.max(0,Math.min(9,Math.round(a0/10)));
    const a=i*10;
    const gx=ml+slot*i+slot/2;
    const va=cmpPenAt(k.recA,k.pa.v,a);
    const vb=cmpPenAt(k.recB,k.pb.v,a);
    guide.innerHTML='<line x1="'+gx.toFixed(1)+'" y1="'+mt+'" x2="'+gx.toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="var(--viz-red)" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
      '<circle cx="'+(gx-slot*0.15).toFixed(1)+'" cy="'+phY(va).toFixed(1)+'" r="2.6" fill="var(--viz-blue)" stroke="var(--viz-white)" stroke-width="1"/>'+
      '<circle cx="'+(gx+slot*0.15).toFixed(1)+'" cy="'+phY(vb).toFixed(1)+'" r="2.6" fill="var(--viz-orange)" stroke="var(--viz-white)" stroke-width="1"/>';
    const unit=(k.srcA===k.srcB)?(k.srcA==='LO'?' mm':'（德马尔指数）'):'';
    tip.innerHTML='<b>柱状对比 · '+a+'°</b><br>'+
      '<span style="color:var(--viz-blue)">●</span> A '+esc(k.labelA)+'：<b>'+cmpN(va,1)+'</b>'+unit+'<br>'+
      '<span style="color:var(--viz-orange)">●</span> B '+esc(k.labelB)+'：<b>'+cmpN(vb,1)+'</b>'+unit+
      (k.srcA===k.srcB?('<br><span style="color:var(--dim)">较强：'+(va>vb?'A':'B')+'（差 '+cmpN(Math.abs(va-vb),1)+'）</span>'):'');
    const wr=el.getBoundingClientRect();
    const tw=tip.offsetWidth||240;
    let lx=(ev.clientX-wr.left)+14;
    if(lx+tw>wr.width-4) lx=Math.max(4,(ev.clientX-wr.left)-tw-14);
    tip.style.left=lx+'px';
    tip.style.top=Math.max(4,(ev.clientY-wr.top)-8)+'px';
    tip.style.display='block';
  };
  svg.addEventListener('mousemove',move);
  svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; guide.innerHTML=''; });
}

export function bindCmpKlineDiffHover(){
  const el=document.querySelector('#cmp_body .cmp-chart[data-cmp-kdiff]');
  if(!el||el.dataset.cmpKdiffBound) return;
  const k=CMP_KLINE;
  const svg=el.querySelector('svg'), tip=el.querySelector('.cmp-chart-tip');
  if(!k||!svg||!tip) return;
  el.dataset.cmpKdiffBound='1';
  const W=cmpNum(el.dataset.w)||720, H=cmpNum(el.dataset.h)||168;
  const ml=cmpNum(el.dataset.ml)||52, mr=cmpNum(el.dataset.mr)||14;
  const mt=cmpNum(el.dataset.mt)||14, mb=cmpNum(el.dataset.mb)||32;
  const ymax=cmpNum(el.dataset.ymax)||1;
  const pw=W-ml-mr, ph=H-mt-mb;
  const X=v=>ml+(v/90)*pw;
  const Y=v=>mt+ph/2-(v/ymax)*(ph/2);
  const guide=document.createElementNS('http://www.w3.org/2000/svg','g');
  guide.setAttribute('pointer-events','none');
  svg.appendChild(guide);
  const move=ev=>{
    const r=svg.getBoundingClientRect();
    if(!r.width||!r.height) return;
    const mx=(ev.clientX-r.left)*W/r.width;
    if(mx<ml-2||mx>W-mr+2){ tip.style.display='none'; guide.innerHTML=''; return; }
    const ang=Math.max(0,Math.min(90,(mx-ml)/pw*90));
    const va=cmpPenAt(k.recA,k.pa.v,ang);
    const vb=cmpPenAt(k.recB,k.pb.v,ang);
    const dv=va-vb;
    const gx=X(ang);
    guide.innerHTML='<line x1="'+gx.toFixed(1)+'" y1="'+mt+'" x2="'+gx.toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="var(--viz-red)" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
      '<circle cx="'+gx.toFixed(1)+'" cy="'+Y(dv).toFixed(1)+'" r="2.8" fill="var(--viz-purple)" stroke="var(--viz-white)" stroke-width="1"/>';
    const same=k.srcA===k.srcB;
    const unit=same?(k.srcA==='LO'?' mm':'（德马尔指数）'):'（来源不同，仅参考）';
    const pct=(vb!==0)?(dv/Math.abs(vb)*100):null;
    tip.innerHTML='<b>A − B 差值</b><br>入射角 '+cmpN(ang,1)+'°<br>'+
      '<span style="color:var(--viz-blue)">●</span> A '+esc(k.labelA)+'：<b>'+cmpN(va,1)+'</b>'+unit+'<br>'+
      '<span style="color:var(--viz-orange)">●</span> B '+esc(k.labelB)+'：<b>'+cmpN(vb,1)+'</b>'+unit+'<br>'+
      '差值 <b>'+cmpN(dv,1)+'</b>'+unit+(pct!=null?('（相对 B '+ (pct>=0?'+':'') + cmpN(pct,1)+'%）'):'')+
      (dv>0?'<br>该角度 <b>A 更厚</b>':(dv<0?'<br>该角度 <b>B 更厚</b>':'<br>两者相同'));
    const wr=el.getBoundingClientRect();
    const tw=tip.offsetWidth||240;
    let lx=(ev.clientX-wr.left)+14;
    if(lx+tw>wr.width-4) lx=Math.max(4,(ev.clientX-wr.left)-tw-14);
    tip.style.left=lx+'px';
    tip.style.top=Math.max(4,(ev.clientY-wr.top)-8)+'px';
    tip.style.display='block';
  };
  svg.addEventListener('mousemove',move);
  svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; guide.innerHTML=''; });
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.bindCmpChartHover = bindCmpChartHover;
window.bindCmpLineDiffHover = bindCmpLineDiffHover;
window.bindCmpKlineHover = bindCmpKlineHover;
window.bindCmpKlineDiffHover = bindCmpKlineDiffHover;
