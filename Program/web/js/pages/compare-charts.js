import { cmpSeriesColor, cmpNum, cmpN, cmpPen, cmpHitpoints, cmpCoefAt, cmpDistMax, cmpTraj, cmpRowHtml, cmpNumRow, cmpTextRow, cmpNiceMax, cmpSlopePreset, cmpSlopeModel, cmpPenAt } from '/js/pages/compare-data.js';
import { cmpSurfSection, bindCmp3dHover } from '/js/pages/compare-3d.js';
import { bindCmpChartHover, bindCmpLineDiffHover, bindCmpKlineHover, bindCmpKlineDiffHover } from '/js/pages/compare-hover.js';

export /* ============================================================================
 * WT 改模工具 · 弹道对比器 · 图表（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/compare-charts.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore compare-charts。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

/* 拖动距离滑块时用 rAF 合并重绘（每次都重建 4~5 张 SVG，合并后不卡） */
function scheduleCmpBody(){
  if(typeof requestAnimationFrame==='function'){
    if(cmpRAF) return;
    cmpRAF=requestAnimationFrame(()=>{ cmpRAF=0; renderCmpBody(); });
  }else{
    renderCmpBody();
  }
}

export function cmpAngleBar(){
  return '<div class="cmp-bar cmp-ctl">'+
    '<b style="font-size:12.5px" title="着角从法线算；斜穿按游戏 slope_effect 表（有目标厚度）">入射角</b>'+
    '<input type="range" id="cmp_ang" min="0" max="90" step="0.5" value="'+CMP.angle+'" aria-label="入射角（度）">'+
    '<input type="number" id="cmp_angn" min="0" max="90" step="0.5" value="'+CMP.angle+'" aria-label="入射角（可直接输入，0~90 度）" title="可直接输入任意角度（0~90°，支持小数）">'+
    '<b id="cmp_angv" style="font-size:13px;color:var(--acc);min-width:36px;display:inline-block">'+CMP.angle+'°</b>'+
    '<span style="width:1px;height:18px;background:var(--line);margin:0 var(--sp-2)"></span>'+
    '<b style="font-size:12.5px" title="目标 RHA 厚度：决定口径/厚度比 x；斜穿/转正表按它取">目标装甲</b>'+
    '<input type="number" id="cmp_armor" min="10" max="500" step="5" value="'+(cmpNum(CMP.targetArmor)||100)+'" aria-label="目标装甲厚度（毫米）" title="目标装甲 RHA 厚度（10~500mm），自调；x=口径/厚度">'+
    '<span style="font-size:11.5px;color:var(--dim)">mm</span>'+
    '<span class="hint" style="font-size:11.5px">斜穿走游戏 <b>slope_effect</b> 表（没有该表的弹回退 cos）；目标厚度决定口径/厚度比</span>'+
    '</div>';
}

export /* 距离滑块（0 ~ 该组弹药的最大有效距离）：驱动「当前距离」穿深、角度折线、K 线柱高。
 * 初始上限先给 10000，选中弹药后由 syncCmpDistUI() 改成这组弹药的实际最远距离；
 * 右边的数字框可直接输入任意距离（滑块按 25m 步进只是方便拖）。 */
function cmpDistBar(){
  return '<div class="cmp-bar cmp-ctl" style="margin-top:var(--sp-4);border-top:1px solid var(--line);padding-top:var(--sp-4)">'+
    '<b style="font-size:12.5px" title="按每发弹的 hitpower 命中威力系数沿距离折减">距离</b>'+
    '<input type="range" id="cmp_dist" min="0" max="'+CMP_DIST_CAP+'" step="10" value="'+Math.round(CMP.dist||0)+'" aria-label="交战距离（米）">'+
    '<input type="number" id="cmp_distn" min="0" max="'+CMP_DIST_CAP+'" step="10" value="'+Math.round(CMP.dist||0)+'" aria-label="交战距离（可直接输入，米）" title="可直接输入任意距离（0~'+CMP_DIST_CAP+' m）">'+
    '<b id="cmp_distv" style="font-size:13px;color:var(--acc);min-width:56px;display:inline-block">'+Math.round(CMP.dist||0)+' m</b>'+
    '<span class="hint" style="font-size:11.5px">按每发弹的 hitpower 命中威力系数沿距离折减（0m = 标称穿深；没有 hitpower 的弹按不衰减处理并标注）</span>'+
    '</div>';
}

export /* 把距离轴上限同步到滑块（选中的弹变了 → 上限跟着变） */
function syncCmpDistUI(dmax){
  const el=$('#cmp_dist');
  if(el){
    el.max=String(dmax);
    el.value=String(Math.round(CMP.dist));
  }
  const num=$('#cmp_distn');
  if(num){ num.max=String(dmax); num.value=String(Math.round(CMP.dist)); }
  const lbl=$('#cmp_distv');
  if(lbl) lbl.textContent=Math.round(CMP.dist)+' m';
}

export function cmpKlineSection(cols,dist){
  const two=(cols||[]).length===2;
  const on=!!CMP.kline;
  let body='';
  if(!two){
    body='<div class="cmp-note">只有两种炮弹对比时可用（当前 '+(cols||[]).length+' 发）。'+
      '再多选/少选都会切到对比表，那里照样能看穿深。'+
      (on?'':' 另外「显示柱状对比」现在是关闭状态。')+'</div>';
  }else if(!on){
    body='<div class="cmp-note">已关闭「显示柱状对比」——勾上右上角的复选框即可画图（其余图表不受影响）。</div>';
  }else{
    body=cmpKlineBody(cols[0],cols[1],dist);
  }
  return '<div class="cmp-sect"><h4>柱状对比 · 差值（入射角） <span class="sub">'+
    ((two&&on)?('当前距离 '+Math.round(dist)+' m · 每 10° 一组 · 下附 A − B 差值曲线'):'两种炮弹对比时可用')+
    '</span><span class="sp"></span>'+
    '<label class="cmp-kl" title="勾选后，正好选 2 发对比时才画柱状对比"><input type="checkbox" data-cmp-kl="1"'+
    (on?' checked':'')+'> 显示柱状对比</label></h4>'+body+'</div>';
}

export function cmpKlineBody(a,b,dist){
  const pa0=cmpPen(a),pb0=cmpPen(b);
  const ca=cmpCoefAt(a,dist), cb=cmpCoefAt(b,dist);
  const pa=pa0?{v:pa0.v*ca.coef,src:pa0.src,tip:pa0.tip}:null;
  const pb=pb0?{v:pb0.v*cb.coef,src:pb0.src,tip:pb0.tip}:null;
  const legend='<div class="cmp-legend"><span><i style="background:var(--viz-blue)"></i>A · '+esc(a.label)+'</span>'+
    '<span><i style="background:var(--viz-orange)"></i>B · '+esc(b.label)+'</span>'+
    '<span style="color:var(--dim)">距离 '+Math.round(dist)+' m（hitpower ×'+cmpN(ca.coef,2)+' / ×'+cmpN(cb.coef,2)+'）</span></div>';
  if(!pa||!pb){
    const who=[!pa?esc(a.label):'',!pb?esc(b.label):''].filter(Boolean).join('、');
    return legend+
      '<div class="cmp-note">柱状对比跳过：'+who+
      ' 没有可算的参考穿深（钢针 LO 参数或德马尔系数），上面的对比表照常看。</div>';
  }
  const angles=[];
  for(let x=0;x<=90;x+=10) angles.push(x);
  const ymax=cmpNiceMax(Math.max(pa.v,pb.v));
  const ydp=ymax<10?2:(ymax<100?1:0);
  const W=720,H=242,ml=48,mr=12,mt=16,mb=40;
  const pw=W-ml-mr, ph=H-mt-mb, slot=pw/angles.length, bw=Math.max(7,slot*0.30);
  const Y=v=>mt+ph-(v/ymax)*ph;
  let g='';
  for(let k=0;k<=4;k++){
    const v=ymax*k/4;
    g+='<line x1="'+ml+'" y1="'+Y(v).toFixed(1)+'" x2="'+(W-mr)+'" y2="'+Y(v).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".13"/>'+
      '<text x="'+(ml-6)+'" y="'+(Y(v)+3).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".6">'+
      cmpN(v,ydp)+'</text>';
  }
  angles.forEach((x,i)=>{
    const cx=ml+slot*i+slot/2;
    const va=cmpPenAt(a,pa.v,x), vb=cmpPenAt(b,pb.v,x);
    const xa=cx-bw-1, xb=cx+1;
    // 90° 时几何近似正好 0；给 1.2px 底座，避免整组「消失」看不出有这个角度档
    const hA=Math.max(1.2,mt+ph-Y(va)), hB=Math.max(1.2,mt+ph-Y(vb));
    g+='<rect x="'+xa.toFixed(1)+'" y="'+(mt+ph-hA).toFixed(1)+'" width="'+bw.toFixed(1)+
      '" height="'+hA.toFixed(1)+'" rx="1" fill="var(--viz-blue)"/>';
    g+='<rect x="'+xb.toFixed(1)+'" y="'+(mt+ph-hB).toFixed(1)+'" width="'+bw.toFixed(1)+
      '" height="'+hB.toFixed(1)+'" rx="1" fill="var(--viz-orange)"/>';
    if(va>vb+1e-9){
      g+='<text x="'+(xa+bw/2).toFixed(1)+'" y="'+(Y(va)-3).toFixed(1)+
        '" text-anchor="middle" font-size="8" fill="var(--viz-blue)">▲</text>';
    }else if(vb>va+1e-9){
      g+='<text x="'+(xb+bw/2).toFixed(1)+'" y="'+(Y(vb)-3).toFixed(1)+
        '" text-anchor="middle" font-size="8" fill="var(--viz-orange)">▲</text>';
    }
    g+='<text x="'+cx.toFixed(1)+'" y="'+(mt+ph+13).toFixed(1)+
      '" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".68">'+x+'°</text>';
  });
  g+='<line x1="'+ml+'" y1="'+(mt+ph)+'" x2="'+(W-mr)+'" y2="'+(mt+ph)+
    '" stroke="currentColor" stroke-opacity=".4"/>';
  // 当前入射角标记（拖角度滑块时这根线会跟着动）
  const cang=Math.max(0,Math.min(90,CMP.angle||0));
  const cangX=ml+(cang/90)*pw;
  g+='<line x1="'+cangX.toFixed(1)+'" y1="'+mt+'" x2="'+cangX.toFixed(1)+'" y2="'+(mt+ph)+
    '" stroke="var(--viz-red)" stroke-opacity=".85" stroke-dasharray="4 3"/>'+
    '<text x="'+cangX.toFixed(1)+'" y="'+(mt-4)+'" text-anchor="middle" font-size="9" fill="var(--viz-red)">'+
    '当前 '+cmpN(cang,1)+'°</text>';
  g+='<text x="'+(ml+pw/2).toFixed(1)+'" y="'+(H-5)+
    '" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7">入射角（每组两根：左=A 右=B，▲ = 该角度更强者）</text>';
  const cym=(mt+ph/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7" transform="rotate(-90 12 '+cym+')">参考穿深</text>';
  const note=(pa.src===pb.src)
    ? ('斜穿按 '+(CMP_SLOPE?'游戏 <b>slope_effect</b> 表（目标装甲 '+cmpN(CMP.targetArmor,0)+'mm）':'几何 cos')+
       '：等效穿深 = 标称 × hitpower系数('+Math.round(dist)+'m) ÷ M(角度)。M 随角度/口径-厚度比变化，'+
       '所以两发弹的比值会随角度变，不是简单一起乘 cos。')
    : '⚠ 两发弹的穿深来源不同（一发是 LO 估算毫米、一发是德马尔相对指数），柱高不能直接当毫米互比，只看同一发随角度的下降趋势。';
  CMP_KLINE={pa,pb,dist,labelA:a.label,labelB:b.label,W,H,ml,mr,mt,mb,ymax,
    recA:a,recB:b,
    srcA:pa.src,srcB:pb.src,
    coefA:ca.coef,coefB:cb.coef};
  return legend+
    '<div class="cmp-chart cmp-kline" data-cmp-kline="1">'+
      '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="入射角与参考穿深柱状对比（A/B 两种颜色并排柱）">'+g+'</svg>'+
      '<div class="cmp-chart-tip"></div>'+
    '</div>'+
    cmpKlineDiffHtml(a,b,dist)+
    '<div class="cmp-note">'+esc(note)+'</div>';
}

export /* K 线图下方附加：A − B 差值曲线（两条曲线接近时看差异用）。
 * 纵轴按最大差值自动放大，0 线以上 = A 更厚、0 线以下 = B 更厚；同源穿深才有单位意义。 */
function cmpKlineDiffHtml(a,b,dist){
  const pa0=cmpPen(a), pb0=cmpPen(b);
  if(!pa0||!pb0) return '';
  const ca=cmpCoefAt(a,dist).coef, cb=cmpCoefAt(b,dist).coef;
  const va0=pa0.v*ca, vb0=pb0.v*cb;
  const pts=[];
  let maxAbs=0;
  for(let ang=0;ang<=90;ang+=5){
    const va=cmpPenAt(a,va0,ang), vb=cmpPenAt(b,vb0,ang);
    const dv=va-vb;
    pts.push({x:ang,y:dv});
    maxAbs=Math.max(maxAbs,Math.abs(dv));
  }
  const ymax=cmpNiceMax(Math.max(maxAbs,1e-6));
  const W=720,H=168,ml=52,mr=14,mt=14,mb=32;
  const pw=W-ml-mr, ph=H-mt-mb;
  const X=v=>ml+(v/90)*pw;
  const Y=v=>mt+ph/2-(v/ymax)*(ph/2);
  let g='';
  [-ymax,0,ymax].forEach(v=>{
    g+='<line x1="'+ml+'" y1="'+Y(v).toFixed(1)+'" x2="'+(W-mr)+'" y2="'+Y(v).toFixed(1)+
      '" stroke="currentColor" stroke-opacity="'+(v===0?'.35':'.13')+'"/>'+
      '<text x="'+(ml-6)+'" y="'+(Y(v)+3).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".6">'+
      cmpN(v,Math.abs(v)<10?2:(Math.abs(v)<100?1:0))+'</text>';
  });
  [0,22.5,45,67.5,90].forEach(v=>{
    g+='<line x1="'+X(v).toFixed(1)+'" y1="'+mt+'" x2="'+X(v).toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="currentColor" stroke-opacity=".06"/>'+
      '<text x="'+X(v).toFixed(1)+'" y="'+(mt+ph+13)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".68">'+v+'°</text>';
  });
  const d='M'+pts.map(p=>X(p.x).toFixed(1)+' '+Y(p.y).toFixed(1)).join(' L');
  g+='<path d="'+d+'" fill="none" stroke="var(--viz-purple)" stroke-width="1.8" stroke-linejoin="round"/>';
  // 当前角度的差值点
  const cang=Math.max(0,Math.min(90,CMP.angle||0));
  const cva=cmpPenAt(a,va0,cang), cvb=cmpPenAt(b,vb0,cang);
  const cdv=cva-cvb;
  g+='<line x1="'+X(cang).toFixed(1)+'" y1="'+mt+'" x2="'+X(cang).toFixed(1)+'" y2="'+(mt+ph)+
    '" stroke="var(--viz-red)" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
    '<circle cx="'+X(cang).toFixed(1)+'" cy="'+Y(cdv).toFixed(1)+'" r="2.8" fill="var(--viz-purple)" stroke="var(--viz-white)" stroke-width="1"/>'+
    '<text x="'+(X(cang)+5).toFixed(1)+'" y="'+(Y(cdv)-5).toFixed(1)+'" font-size="9" fill="var(--viz-purple)">当前 '+cmpN(cdv,1)+'</text>';
  const cym=(mt+ph/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7" transform="rotate(-90 12 '+cym+')">A − B</text>';
  return '<div class="cmp-chart cmp-kdiff" data-cmp-kdiff="1" data-w="'+W+'" data-h="'+H+
    '" data-ml="'+ml+'" data-mr="'+mr+'" data-mt="'+mt+'" data-mb="'+mb+'" data-ymax="'+ymax+'">'+
    '<div class="cmp-legend" style="margin:var(--sp-3) 0 var(--sp-1)"><span><i style="background:var(--viz-purple)"></i>差值曲线 A − B（0 以上 = A 更厚，0 以下 = B 更厚）</span>'+
      '<span style="color:var(--dim)">纵轴按最大差值放大到 ±'+cmpN(ymax,1)+'</span></div>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="A−B 穿深差值曲线（入射角）">'+g+'</svg>'+
    '<div class="cmp-chart-tip"></div></div>';
}

export /* ---------------- 折线图 / 曲面（全部纯 SVG，无第三方库）---------------- */
/* 通用折线画法：series=[{label,color,pts:[{x,y}],dash}] */
function cmpLineSvg(series,opt){
  opt=opt||{};
  const W=opt.w||720,H=opt.h||220,ml=52,mr=14,mt=14,mb=38;
  const pw=W-ml-mr, ph=H-mt-mb;
  const xmax=opt.xmax>0?opt.xmax:1;
  let ymax=0;
  for(const s of series) for(const p of s.pts){ if(p.y>ymax) ymax=p.y; }
  ymax=cmpNiceMax(ymax);
  const ydp=ymax<10?2:(ymax<100?1:0);
  const xdp=xmax<10?2:(xmax<100?1:0);
  const X=v=>ml+(Math.max(0,Math.min(xmax,v))/xmax)*pw;
  const Y=v=>mt+ph-(Math.max(0,Math.min(ymax,v))/ymax)*ph;
  let g='';
  for(let k=0;k<=4;k++){
    const v=ymax*k/4;
    g+='<line x1="'+ml+'" y1="'+Y(v).toFixed(1)+'" x2="'+(W-mr)+'" y2="'+Y(v).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".13"/>'+
      '<text x="'+(ml-6)+'" y="'+(Y(v)+3).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".6">'+
      cmpN(v,ydp)+'</text>';
  }
  for(let k=0;k<=4;k++){
    const v=xmax*k/4;
    g+='<line x1="'+X(v).toFixed(1)+'" y1="'+mt+'" x2="'+X(v).toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="currentColor" stroke-opacity=".06"/>'+
      '<text x="'+X(v).toFixed(1)+'" y="'+(mt+ph+13)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".68">'+
      cmpN(v,xdp)+'</text>';
  }
  for(const s of series){
    if(!s.pts||!s.pts.length) continue;
    const d='M'+s.pts.map(p=>X(p.x).toFixed(1)+' '+Y(p.y).toFixed(1)).join(' L');
    g+='<path d="'+d+'" fill="none" stroke="'+s.color+'" stroke-width="1.7" stroke-linejoin="round"'+
      (s.dash?' stroke-dasharray="4 3"':'')+'/>';
    const last=s.pts[s.pts.length-1];
    g+='<circle cx="'+X(last.x).toFixed(1)+'" cy="'+Y(last.y).toFixed(1)+'" r="2.1" fill="'+s.color+'"/>';
  }
  // 当前值标记线（入射角 / 距离滑块变化时能看到图里对应位置真的动了）
  if(opt.markX!=null&&isFinite(opt.markX)){
    const mx=X(opt.markX);
    g+='<line x1="'+mx.toFixed(1)+'" y1="'+mt+'" x2="'+mx.toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="var(--viz-red)" stroke-opacity=".8" stroke-dasharray="4 3"/>'+
      '<text x="'+mx.toFixed(1)+'" y="'+(mt-4)+'" text-anchor="middle" font-size="9" fill="var(--viz-red)">'+
      esc(opt.markLabel||('当前 '+cmpN(opt.markX,1)))+'</text>';
  }
  g+='<line x1="'+ml+'" y1="'+(mt+ph)+'" x2="'+(W-mr)+'" y2="'+(mt+ph)+
    '" stroke="currentColor" stroke-opacity=".4"/>';
  const cym=(mt+ph/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7" transform="rotate(-90 12 '+cym+')">'+
    esc(opt.ylabel||'')+'</text>';
  g+='<text x="'+(ml+pw/2).toFixed(1)+'" y="'+(H-5)+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7">'+
    esc(opt.xlabel||'')+'</text>';
  return {g,W,H};
}

export function cmpLegendHtml(series,sub){
  return '<div class="cmp-legend">'+series.map(s=>'<span><i style="background:'+s.color+'"></i>'+esc(s.label)+'</span>').join('')+
    (sub?'<span style="color:var(--dim)">'+esc(sub)+'</span>':'')+'</div>';
}

export function cmpChartCard(title,sub,series,opt,note){
  if(!series.length) return '';
  const sv=cmpLineSvg(series,opt);
  const idx=CMP_CHARTS.length;
  CMP_CHARTS.push({title,series,opt:opt||{},w:sv.W,h:sv.H});
  const key=title;
  const diffOn=!!CMP_DIFF_ON[key];
  const diffToggle=(series.length===2)
    ?'<span class="sp"></span><label class="cmp-kl" title="在这张图下方追加 A − B 差值曲线（纵轴按最大差值放大，两发接近时也能看出差异）">'+
      '<input type="checkbox" data-cmp-diff="1" data-cmp-diff-key="'+esc(key)+'"'+(diffOn?' checked':'')+'> 显示差值 A−B</label>'
    :'';
  return '<div class="cmp-sect"><h4>'+esc(title)+' <span class="sub">'+esc(sub)+'</span>'+diffToggle+'</h4>'+
    cmpLegendHtml(series)+
    '<div class="cmp-chart" data-cmp-chart-idx="'+idx+'">'+
      '<svg viewBox="0 0 '+sv.W+' '+sv.H+'" role="img" aria-label="'+esc(title)+'">'+sv.g+'</svg>'+
      '<div class="cmp-chart-tip"></div></div>'+
    (diffOn?cmpLineDiffHtml(series,opt||{},title):'')+
    (note?'<div class="cmp-note">'+note+'</div>':'')+'</div>';
}

export /* 折线图的差值曲线（同一张图的两条线 A−B）：纵轴按最大差值对称放大，0 线以上 A 更大 */
function cmpLineDiffHtml(series,opt,title){
  if(!series||series.length!==2) return '';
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
  const xmax=opt.xmax>0?opt.xmax:1;
  const N=60, pts=[];
  let maxAbs=0;
  for(let k=0;k<=N;k++){
    const x=xmax*k/N;
    const a=interp(series[0].pts,x), b=interp(series[1].pts,x);
    if(a==null||b==null) continue;
    const dv=a-b;
    pts.push({x,y:dv,a,b});
    maxAbs=Math.max(maxAbs,Math.abs(dv));
  }
  if(!pts.length) return '';
  const ymax=cmpNiceMax(Math.max(maxAbs,1e-6));
  const W=opt.w||720,H=150,ml=52,mr=14,mt=14,mb=32;
  const pw=W-ml-mr, ph=H-mt-mb;
  const X=v=>ml+(Math.max(0,Math.min(xmax,v))/xmax)*pw;
  const Y=v=>mt+ph/2-(v/ymax)*(ph/2);
  let g='';
  [-ymax,0,ymax].forEach(v=>{
    g+='<line x1="'+ml+'" y1="'+Y(v).toFixed(1)+'" x2="'+(W-mr)+'" y2="'+Y(v).toFixed(1)+
      '" stroke="currentColor" stroke-opacity="'+(v===0?'.35':'.13')+'"/>'+
      '<text x="'+(ml-6)+'" y="'+(Y(v)+3).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".6">'+
      cmpN(v,Math.abs(v)<10?2:(Math.abs(v)<100?1:0))+'</text>';
  });
  for(let k=0;k<=4;k++){
    const v=xmax*k/4;
    g+='<line x1="'+X(v).toFixed(1)+'" y1="'+mt+'" x2="'+X(v).toFixed(1)+'" y2="'+(mt+ph)+
      '" stroke="currentColor" stroke-opacity=".06"/>'+
      '<text x="'+X(v).toFixed(1)+'" y="'+(mt+ph+13)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".68">'+
      cmpN(v,xmax<10?2:(xmax<100?1:0))+'</text>';
  }
  const d='M'+pts.map(p=>X(p.x).toFixed(1)+' '+Y(p.y).toFixed(1)).join(' L');
  g+='<path d="'+d+'" fill="none" stroke="var(--viz-purple)" stroke-width="1.8" stroke-linejoin="round"/>';
  // 当前值标记（距离/入射角滑块位置）
  if(opt.markX!=null&&isFinite(opt.markX)){
    const cx=Math.max(0,Math.min(xmax,opt.markX));
    const ca=interp(series[0].pts,cx), cb=interp(series[1].pts,cx);
    if(ca!=null&&cb!=null){
      g+='<line x1="'+X(cx).toFixed(1)+'" y1="'+mt+'" x2="'+X(cx).toFixed(1)+'" y2="'+(mt+ph)+
        '" stroke="var(--viz-red)" stroke-opacity=".75" stroke-dasharray="4 3"/>'+
        '<circle cx="'+X(cx).toFixed(1)+'" cy="'+Y(ca-cb).toFixed(1)+'" r="2.8" fill="var(--viz-purple)" stroke="var(--viz-white)" stroke-width="1"/>'+
        '<text x="'+(X(cx)+5).toFixed(1)+'" y="'+(Y(ca-cb)-5).toFixed(1)+'" font-size="9" fill="var(--viz-purple)">当前 '+cmpN(ca-cb,1)+'</text>';
    }
  }
  const cym=(mt+ph/2).toFixed(1);
  g+='<text x="12" y="'+cym+'" text-anchor="middle" font-size="10" fill="currentColor" fill-opacity=".7" transform="rotate(-90 12 '+cym+')">A − B</text>';
  const idx=CMP_LINEDIFFS.length;
  CMP_LINEDIFFS.push({series,opt,title,xmax,ymax,W,H,ml,mr,mt,mb});
  return '<div class="cmp-chart cmp-kdiff" data-cmp-lindiff="'+idx+'" data-w="'+W+'" data-h="'+H+
    '" data-ml="'+ml+'" data-mr="'+mr+'" data-mt="'+mt+'" data-mb="'+mb+'" data-ymax="'+ymax+
    '"><div class="cmp-legend" style="margin:var(--sp-3) 0 var(--sp-1)"><span><i style="background:var(--viz-purple)"></i>'+
    esc(title)+' 差值 A − B（0 以上 = A 更大）</span><span style="color:var(--dim)">纵轴按最大差值放大到 ±'+cmpN(ymax,1)+'</span></div>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(title)+' A−B 差值曲线">'+g+'</svg>'+
    '<div class="cmp-chart-tip"></div></div>';
}

export /* ① 穿深随距离（真实 hitpower 折减） */
function cmpDistChart(cols){
  const dmax=cmpDistMax(cols);
  const series=[], noHit=[];
  cols.forEach((r,i)=>{
    const p=cmpPen(r);
    if(!p) return;
    const hp=cmpHitpoints(r);
    if(!hp.length) noHit.push(r.label);
    const pts=[];
    const N=48;
    for(let k=0;k<=N;k++){
      const d=dmax*k/N;
      pts.push({x:d,y:cmpPenAt(r,p.v*cmpCoefAt(r,d).coef,CMP.angle)});
    }
    series.push({label:r.label,color:cmpSeriesColor(i),pts:pts,dash:!hp.length});
  });
  if(!series.length){
    return '<div class="cmp-sect"><h4>穿深随距离</h4><div class="cmp-note">选中的弹药都没有可算的参考穿深，跳过。</div></div>';
  }
  const note='按 <b>hitpower</b> 距离系数线性插值，再按当前入射角 '+cmpN(CMP.angle,1)+'° 算斜穿：'+
    (CMP_SLOPE?('游戏 <b>slope_effect</b> 表（目标装甲 '+cmpN(CMP.targetArmor,0)+'mm；等效厚度 ×M）'):'几何 cos 近似（游戏斜穿表未加载）')+
    (noHit.length?'；虚线 = 没有 hitpower 距离数据（'+esc(noHit.join('、'))+'），只能按 0m 值画平线':'')+'。';
  return cmpChartCard('穿深随距离','0~'+Math.round(dmax)+' m · 当前角度 '+cmpN(CMP.angle,1)+'°',series,
    {xmax:dmax,xlabel:'距离（m）',ylabel:'参考穿深',markX:Math.max(0,Math.min(dmax,CMP.dist||0)),
     markLabel:'当前 '+Math.round(CMP.dist||0)+' m'},note);
}

export /* ② 当前距离下：穿深随入射角 */
function cmpAngChart(cols,dist){
  const series=[];
  cols.forEach((r,i)=>{
    const p=cmpPen(r);
    if(!p) return;
    const coef=cmpCoefAt(r,dist).coef;
    const pts=[];
    for(let a=0;a<=90;a+=5) pts.push({x:a,y:cmpPenAt(r,p.v*coef,a)});
    series.push({label:r.label,color:cmpSeriesColor(i),pts:pts});
  });
  if(!series.length) return '';
  return cmpChartCard('穿深随入射角','当前距离 '+Math.round(dist)+' m',series,
    {xmax:90,xlabel:'入射角（°）',ylabel:'参考穿深',markX:CMP.angle,markLabel:'当前 '+CMP.angle+'°'},
    (CMP_SLOPE
      ?('<b>按游戏 slope_effect 表</b>（目标装甲 '+cmpN(CMP.targetArmor,0)+'mm，x=口径/厚度），不是纯 cos；图中拐点就是转正/偏转变化。')
      :'几何近似：穿深(θ) = 当前距离穿深 × cos(θ)（游戏斜穿表未加载）。'));
}

export /* 转正 / 斜穿表：游戏 slope_effect 表 → M / θ_eff / Δθ / k / 斜穿后穿深 */
function cmpNormSection(cols,dist){
  if(!CMP_SLOPE) return '';
  const armor=Math.max(1,cmpNum(CMP.targetArmor)||100);
  const rows=cols.map(r=>{
    const p=cmpPen(r);
    const base=p?p.v*cmpCoefAt(r,dist).coef:null;
    const m=cmpSlopeModel(r,CMP.angle);
    const preset=cmpSlopePreset(r);
    const cal=(cmpNum(r.caliber)||0)*1000;
    const x=cal>0?cal/armor:null;
    if(!m){
      return '<tr><td>'+esc(r.label)+'</td><td class="mono">'+(preset?esc(preset):'—')+
        '</td><td>'+(x!=null?cmpN(x,2):'—')+'</td><td colspan="4" style="color:var(--dim)">无 slopeEffect 数据（HE/HEAT/ATGM 等），用几何 cos</td></tr>';
    }
    return '<tr><td>'+esc(r.label)+'</td><td class="mono">'+esc(m.preset||'—')+
      '</td><td>'+(x!=null?cmpN(x,2):'—')+'</td><td>'+cmpN(m.M,2)+
      '</td><td>'+cmpN(m.eff,1)+'°</td><td style="color:'+(m.delta>=0?'var(--ok)':'var(--warn)')+'">'+
      (m.delta>=0?'+':'')+cmpN(m.delta,1)+'°'+
      '</td><td>'+cmpN(m.k,2)+
      '</td><td>'+(base!=null?cmpN(base/m.M,1):'—')+'</td></tr>';
  }).join('');
  return '<div class="cmp-sect"><h4>转正 / 斜穿（游戏 slope_effect 表） <span class="sub">目标装甲 '+
    cmpN(armor,0)+' mm · 当前 '+cmpN(CMP.angle,1)+'° · 距离 '+Math.round(dist)+' m</span></h4>'+
    '<div class="cmp-table-wrap"><table class="cmp-table"><thead><tr>'+
    '<th>弹</th><th>slopeEffectPreset</th><th>x=口径/厚度</th><th>M（厚度倍率）</th>'+
    '<th>θ_eff</th><th>Δθ（转正角）</th><th>转正系数 k</th><th>斜穿后穿深</th></tr></thead><tbody>'+
    rows+'</tbody></table></div>'+
    '<div class="cmp-note">M = 游戏装甲厚度倍率（表角 0°=掠射、90°=垂直；着角 θ=90°−表角）；'+
    'θ_eff = acos(1/M)；Δθ = θ−θ_eff（<b>正=转正、负=转正损失/偏转</b>）；'+
    'k = (1/M)/cosθ（&gt;1 转正占优，&lt;1 转正损失）；斜穿后穿深 = 距离穿深 ÷ M。'+
    'x≥7（过穿）按 M=1；目标厚度可在顶部「目标装甲」里自调。'+
    '不同弹种的实际斜率不同，所以这里按每发的 slopeEffectPreset 分别查表，不是统一公式。</div></div>';
}

export /* ③ 弹道示意（简化质点模型 → 相对炮线下坠；只比平直度） */
function cmpTrajChart(cols){
  const dmax=Math.min(cmpDistMax(cols),3000);
  const series=[], skip=[];
  cols.forEach((r,i)=>{
    const t=cmpTraj(r,dmax);
    if(!t){ skip.push(r.label); return; }
    series.push({label:r.label,color:cmpSeriesColor(i),pts:t});
  });
  if(!series.length) return '';
  const note='简化质点模型（0.5·ρ·Cx·S·v² 阻力 + 重力，0° 平射，S=π(口径/2)²，钢针用 ballisticCaliber），'+
    '<b>只用来比较谁更平直</b>，不是游戏内弹道'+
    (skip.length?'；数据缺失跳过：'+esc(skip.join('、')):'')+'。';
  return cmpChartCard('弹道示意（相对炮线下坠）','0~'+Math.round(dmax)+' m · 下坠越小越平直',series,
    {xmax:dmax,xlabel:'距离（m）',ylabel:'下坠（m）',markX:Math.max(0,Math.min(dmax,CMP.dist||0)),
     markLabel:'当前 '+Math.round(Math.max(0,Math.min(dmax,CMP.dist||0)))+' m'},note);
}

export function renderCmpBody(){
  CMP_CHARTS=[]; CMP_LINEDIFFS=[]; CMP_KLINE=null;
  const box=$('#cmp_body');
  if(!box) return;
  const cols=CMP.sel.map(k=>CMP.recs.get(k)).filter(Boolean);
  if(!cols.length){
    box.innerHTML='<div style="padding:var(--sp-5) var(--sp-1);color:var(--dim);font-size:12.5px">'+
      '在上面搜索并「＋ 加入」2~4 发弹药：会并排对比 <b>名称 / 国别 / 弹种 · 初速 · 弹重 · 口径 · 阻力 Cx · 参考穿深 · 装药</b>；'+
      '选完会出现「<b>穿深随距离</b>」「<b>穿深随入射角（当前距离）</b>」「<b>弹道示意</b>」「<b>角度×距离穿深曲面</b>」四张图，'+
      '「<b>柱状对比</b>」区块常驻，勾上「显示柱状对比」且正好选 2 发时才画。用上面的「距离 / 入射角」滑块调。</div>'+
      // 一发都没选时 K 线区块也不消失（用户要求：区块一直存在，只是给提示）
      '<div class="cmp-charts">'+cmpKlineSection(cols,CMP.dist)+'</div>';
    return;
  }
  const pens=cols.map(r=>cmpPen(r));
  // 穿深来源不一致（LO 毫米 vs 德马尔指数）时不能比大小 → 穿深行不做「最优」高亮
  const penSrcs=new Set(pens.filter(Boolean).map(p=>p.src));
  const penBetter=(penSrcs.size>1)?null:'max';
  CMP.penMixed=penSrcs.size>1;      // 滑块拖动时沿用同一判断（混用来源就不高亮）
  // 距离轴：取选中弹药里最远的那发；滑块位置越界就夹回来
  const dmax=cmpDistMax(cols);
  CMP.dist=Math.max(0,Math.min(dmax,cmpNum(CMP.dist)||0));
  const dist=CMP.dist;
  const coefs=cols.map(r=>cmpCoefAt(r,dist));
  syncCmpDistUI(dmax);
  const head='<tr><th style="width:132px">字段</th>'+cols.map(r=>'<th>'+esc(r.label)+
    '<div style="display:flex;gap:3px;flex-wrap:wrap;margin-top:var(--sp-1)">'+
    (r.bulletType?'<span class="tag">'+esc(r.bulletType)+'</span>':'')+
    (r.country?'<span class="tag ok">'+esc(r.country)+'</span>':'')+
    '<span class="tag">'+esc(r.where)+'</span>'+
    (r.detailError?'<span class="tag bad">明细读取失败</span>':'')+
    '</div></th>').join('')+'</tr>';
  const rows=[];
  rows.push(cmpTextRow('国别',cols.map(r=>esc(r.country||'—'))));
  rows.push(cmpTextRow('弹种 bulletType',cols.map(r=>r.bulletType?'<span class="tag">'+esc(r.bulletType)+'</span>':'—')));
  rows.push(cmpTextRow('类别',cols.map(r=>esc(r.catCn||'—'))));
  rows.push(cmpNumRow('初速','m/s',cols.map(r=>r.speed),0,'max'));
  rows.push(cmpNumRow('末端速度','m/s',cols.map(r=>r.endSpeed),0,'max'));
  rows.push(cmpNumRow('弹重','kg',cols.map(r=>r.mass),2,null));
  rows.push(cmpNumRow('口径','mm',cols.map(r=>(r.caliber==null?null:r.caliber*1000)),1,null));
  rows.push(cmpNumRow('阻力 Cx','',cols.map(r=>r.cx),3,'min'));
  rows.push(cmpNumRow('阻力修正 CxK','',cols.map(r=>r.cxK),3,'min'));
  rows.push(cmpTextRow('参考穿深 0m·0°',cols.map((r,i)=>{
    const p=pens[i];
    if(!p) return '—';
    return '<b>'+cmpN(p.v,1)+'</b> <span class="tag '+(p.src==='LO'?'ok':'')+'" title="'+esc(p.tip)+'">'+
      esc(p.src==='LO'?'LO 估算 mm':'德马尔指数（非 mm）')+'</span>';
  })));
  rows.push(cmpNumRow('距离折减系数（'+Math.round(dist)+'m）','',
    cols.map((r,i)=>(coefs[i].has?coefs[i].coef:null)),3,'max'));
  rows.push({label:'等效穿深（'+Math.round(dist)+'m · '+CMP.angle+'°）',labelId:'cmp_angrow',better:penBetter,
    cells:cols.map((r,i)=>{
      const p=pens[i];
      if(!p) return {html:'—',val:null};
      const c=coefs[i];
      const v=cmpPenAt(r,p.v*c.coef,CMP.angle);
      return {html:cmpN(v,1),val:v,
        attr:' data-cmp-key="'+esc(r.key)+'" data-cmp-base="'+p.v+'" data-cmp-coef="'+c.coef+'"'};
    })});
  if(cols.some(r=>r.hitpower&&r.hitpower.length)){
    rows.push(cmpTextRow('命中威力 hitpower（距离→系数）',cols.map(r=>{
      const hp=cmpHitpoints(r);
      if(!hp.length) return '—';
      return '<span class="mono" style="font-size:10.5px">'+hp.map(p=>
        cmpN(p.d,0)+'m → '+cmpN(p.c,2)).join(' · ')+'</span>';
    })));
  }
  rows.push(cmpTextRow('装药',cols.map(r=>{
    if(!r.explosiveType&&r.explosiveMass==null) return '—';
    const st=explosiveStrength(r.explosiveType);
    const tnt=(st!=null&&r.explosiveMass!=null)
      ?' <span class="hint" style="font-size:11px">≈'+cmpN(st*r.explosiveMass,1)+' kg TNT</span>':'';
    return (r.explosiveType?esc(r.explosiveType):'—')+
      (r.explosiveMass!=null?' · '+cmpN(r.explosiveMass,2)+' kg':'')+tnt;
  })));
  rows.push(cmpTextRow('角度修正预设',cols.map(r=>{
    const p=r.proj||{};
    const bits=[];
    if(p.normalizationPreset) bits.push('归一化 '+p.normalizationPreset);
    if(p.slopeEffectPreset) bits.push('斜穿 '+p.slopeEffectPreset);
    if(p.ricochetPreset) bits.push('跳弹 '+p.ricochetPreset);
    return bits.length?'<span class="mono" style="font-size:10.5px">'+esc(bits.join(' · '))+'</span>'
      :'<span style="color:var(--dim);font-size:11px">无预设 → 用几何近似</span>';
  })));
  if(cols.some(r=>r.dart&&r.dart.workingLength!=null)){
    rows.push(cmpTextRow('钢针参数',cols.map(r=>{
      const d=r.dart;
      if(!d||d.workingLength==null) return '—';
      return '杆长 '+cmpN(d.workingLength,0)+' mm · D '+cmpN(d.D,1)+' mm · L/D '+cmpN(d.ld,2)+
        ' · '+esc(d.materialCn||d.material||'');
    })));
  }
  rows.push(cmpTextRow('出处（武器文件）',cols.map(r=>{
    const f=(r.blk||'').split('/').pop()||'—';
    return '<span class="mono" style="font-size:10.5px" title="'+esc(r.blk||'')+'">'+esc(f)+'</span>'+
      (r.belt&&r.belt!=='<default>'
        ?'<div class="mono" style="font-size:10px;color:var(--dim)">弹链 '+esc(r.belt)+' #'+esc(r.index)+'</div>'
        :'');
  })));
  if(cols.some(r=>r.users&&r.users.length)){
    rows.push(cmpTextRow('使用载具（wpcost 反查）',cols.map(r=>{
      const us=(r.users||[]);
      if(!us.length) return '—';
      return esc(us.slice(0,3).join('、'))+(us.length>3?'…':'')+
        ' <span style="color:var(--dim);font-size:11px">（共 '+us.length+' 台）</span>';
    })));
  }
  const missing=CMP.sel.filter(k=>!CMP.recs.has(k));
  const extra=missing.length
    ?'<div style="margin-top:var(--sp-3);color:var(--dim);font-size:11.5px">还在读取明细：'+missing.length+' 发…</div>':'';
  // 服务端还没重启 / 老版本没有 /api/ammo-detail 时：明确说明，别让人以为数据就是空的
  const noDetail=cols.some(r=>r.detailError)
    ?'<div style="margin-top:var(--sp-3);color:var(--warn);font-size:11.5px">'+
     '服务端没有返回明细（<code>/api/ammo-detail</code> 不可用，重启服务后即可读 Cx / 德马尔系数 / 钢针穿深）；'+
     '当前只显示弹药库里的基础字段（口径 / 弹重 / 初速 / 装药）。</div>':'';
  // 柱状对比区块常驻（内部门槛：正好 2 发 + 勾选了「显示柱状对比」）
  const chart=cmpKlineSection(cols,dist);
  const charts='<div class="cmp-charts">'+chart+
    cmpDistChart(cols)+cmpAngChart(cols,dist)+cmpTrajChart(cols)+cmpSurfSection(cols,dmax)+cmpNormSection(cols,dist)+'</div>';
  box.innerHTML='<div class="cmp-table-wrap"><table class="cmp-table"><thead>'+head+'</thead><tbody>'+
    rows.map(cmpRowHtml).join('')+'</tbody></table></div>'+
    '<div style="margin-top:var(--sp-3);color:var(--dim);font-size:11.5px">底色 = 该行更优（穿深 / 初速 / 距离系数取最大，阻力取最小）。'+
    '穿深是<b>工具内估算值</b>（钢针 LO / 普通 AP 德马尔，再乘 hitpower 距离系数，并按游戏 <b>slope_effect</b> 表算斜穿），不是游戏内实测。</div>'+
    noDetail+extra+charts;
  bindCmp3dHover();
  bindCmpChartHover();
  bindCmpLineDiffHover();
  bindCmpKlineHover();
  bindCmpKlineDiffHover();
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.scheduleCmpBody = scheduleCmpBody;
window.cmpAngleBar = cmpAngleBar;
window.cmpDistBar = cmpDistBar;
window.syncCmpDistUI = syncCmpDistUI;
window.cmpKlineSection = cmpKlineSection;
window.cmpKlineBody = cmpKlineBody;
window.cmpKlineDiffHtml = cmpKlineDiffHtml;
window.cmpLineSvg = cmpLineSvg;
window.cmpLegendHtml = cmpLegendHtml;
window.cmpChartCard = cmpChartCard;
window.cmpLineDiffHtml = cmpLineDiffHtml;
window.cmpDistChart = cmpDistChart;
window.cmpAngChart = cmpAngChart;
window.cmpNormSection = cmpNormSection;
window.cmpTrajChart = cmpTrajChart;
window.renderCmpBody = renderCmpBody;
