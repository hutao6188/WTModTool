import { cmpSeriesColor, cmpNum, cmpN, cmpPen, cmpCoefAt, updateCmpAngle, cmpPenAt, cmpHeatmap, cmp3dGeom, cmp3dAttrs, cmpSurfCtx } from '/js/pages/compare-data.js';
import { scheduleCmpBody, renderCmpBody } from '/js/pages/compare-charts.js';

export /* ============================================================================
 * WT 改模工具 · 弹道对比器 · 3D 曲面（从 legacy/03-app-main.js 逐字符迁出）
 *
 * 形态：**经典脚本**（非 ES module）—— 见 ARCH-CONTRACT §8.1 / F1 接口合理化。
 * 加载位置：index.html 里 legacy/03 之后、已有 pages/* 之后
 *   <script src="/js/pages/compare-3d.js?v=3.9.9"></script>
 * 归属：本文件里的符号都是显式登记在 web/js/global-api.json 的「全局 API 面」；
 *       新增/删除符号必须同步改清单，否则 tools/check_web_surface.py 会 FAIL。
 * 维护：只做逐字符搬运，**不要在这里顺手重构**；回滚 python B4-migrate.py restore compare-3d。
 * ========================================================================== */

/* 以下符号自 legacy/03-app-main.js 原样搬入（顺序与原文一致，便于 diff）。 */

function cmpSurface3d(rec,dmax,scaleMax,amax,opts){
  const p0=cmpPen(rec);
  if(!p0) return '<div class="cmp-hm-na">这发没有可算的穿深，跳过曲面</div>';
  amax=cmpNum(amax); if(!(amax>0)) amax=90;
  const g0=cmp3dGeom(opts);
  const {W,H,ml,mr,mt,mb,na,nd,dx,dcx,dcy,az}=g0;
  const pw=W-ml-mr, ph=H-mt-mb, baseY=mt+ph;
  const sz=ph*0.56/(scaleMax>0?scaleMax:1);
  const X=(i,j)=>ml+i*dx+j*dcx;
  const Y=(i,j,v)=>baseY-j*dcy-v*sz;
  const vals=[];
  for(let j=0;j<nd;j++){
    const d=dmax*j/(nd-1);
    const coef=cmpCoefAt(rec,d).coef;
    const row=[];
    for(let i=0;i<na;i++) row.push(cmpPenAt(rec,p0.v*coef,amax*i/(na-1)));
    vals.push(row);
  }
  let g='';
  for(let j=0;j<nd;j++)
    g+='<path d="M'+X(0,j).toFixed(1)+' '+Y(0,j,0).toFixed(1)+' L'+X(na-1,j).toFixed(1)+' '+Y(na-1,j,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".10" fill="none"/>';
  for(let i=0;i<na;i++)
    g+='<path d="M'+X(i,0).toFixed(1)+' '+Y(i,0,0).toFixed(1)+' L'+X(i,nd-1).toFixed(1)+' '+Y(i,nd-1,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".10" fill="none"/>';
  for(let j=0;j<nd;j++){
    let d='M';
    for(let i=0;i<na;i++) d+=(i?' L':'')+X(i,j).toFixed(1)+' '+Y(i,j,vals[j][i]).toFixed(1);
    g+='<path d="'+d+'" fill="none" stroke="var(--viz-blue)" stroke-opacity=".9" stroke-width="1.2"/>';
  }
  for(let i=0;i<na;i++){
    let d='M';
    for(let j=0;j<nd;j++) d+=(j?' L':'')+X(i,j).toFixed(1)+' '+Y(i,j,vals[j][i]).toFixed(1);
    g+='<path d="'+d+'" fill="none" stroke="var(--viz-orange)" stroke-opacity=".35" stroke-width=".9"/>';
  }
  g+='<text x="'+(X(0,0)+2).toFixed(1)+'" y="'+(Y(0,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">0°</text>';
  g+='<text x="'+(X(na-1,0)+2).toFixed(1)+'" y="'+(Y(na-1,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">'+
    (Math.round(amax*10)/10)+'°</text>';
  g+='<text x="'+(X(0,0)-7).toFixed(1)+'" y="'+(Y(0,0,0)+4).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">0m</text>';
  g+='<text x="'+(X(0,nd-1)-7).toFixed(1)+'" y="'+(Y(0,nd-1,0)-2).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">'+
    Math.round(dmax)+'m</text>';
  g+='<text x="'+(X(0,0)).toFixed(1)+'" y="'+(Y(0,0,scaleMax)-8).toFixed(1)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".75">穿深</text>';
  // 当前值红点
  const cj=Math.max(0,Math.min(1,(CMP.dist||0)/dmax));
  const ci=Math.max(0,Math.min(1,(CMP.angle||0)/amax));
  const dc=dmax*cj, cc=cmpCoefAt(rec,dc).coef;
  const vc=cmpPenAt(rec,p0.v*cc,CMP.angle);
  const px=ml+ci*(na-1)*dx+cj*(nd-1)*dcx;
  const py=baseY-cj*(nd-1)*dcy-vc*sz;
  g+='<circle cx="'+px.toFixed(1)+'" cy="'+py.toFixed(1)+'" r="3.2" fill="var(--viz-red)" stroke="var(--viz-white)" stroke-width="1"/>'+
    '<text x="'+(px+5).toFixed(1)+'" y="'+(py-5).toFixed(1)+'" font-size="8.5" fill="var(--viz-red)">当前</text>';
  return '<div class="cmp-surf3d" data-cmp3d-key="'+esc(rec.key)+'" '+cmp3dAttrs(g0,dmax,scaleMax,amax)+'>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="角度×距离穿深 3D 线框曲面（可旋转，鼠标悬停读数）">'+g+'</svg>'+
    '<div class="cmp-surf3d-tip"></div></div>';
}

export function cmpSurface3dOverlay(cols,dmax,scaleMax,amax,opts){
  const list=(cols||[]).filter(r=>cmpPen(r));
  if(list.length<2) return '';
  opts=opts||{};
  const big=!!opts.big;
  const W=opts.w||(big?1100:520), H=opts.h||(big?680:300);
  const ml=big?64:46, mr=big?26:16, mt=big?26:22, mb=big?40:30;
  const n=Math.max(5,Math.min(30,parseInt(CMP.gridN||13,10)||13));
  const na=n, nd=Math.max(4,Math.round(n*0.75));
  const pw=W-ml-mr, ph=H-mt-mb;
  const dx=pw*0.58/(na-1);
  const djx0=pw*0.30/(nd-1), djy0=ph*0.34/(nd-1);
  const R=Math.hypot(djx0,djy0);
  const az=(CMP.yaw3d!=null)?CMP.yaw3d:Math.atan2(djy0,djx0);
  const dcx=R*Math.cos(az), dcy=R*Math.sin(az);
  const baseY=mt+ph;
  const sz=ph*0.56/(scaleMax>0?scaleMax:1);
  const X=(i,j)=>ml+i*dx+j*dcx;
  const Y=(i,j,v)=>baseY-j*dcy-v*sz;
  let g='', legend=[];
  for(let j=0;j<nd;j++)
    g+='<path d="M'+X(0,j).toFixed(1)+' '+Y(0,j,0).toFixed(1)+' L'+X(na-1,j).toFixed(1)+' '+Y(na-1,j,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".10" fill="none"/>';
  for(let i=0;i<na;i++)
    g+='<path d="M'+X(i,0).toFixed(1)+' '+Y(i,0,0).toFixed(1)+' L'+X(i,nd-1).toFixed(1)+' '+Y(i,nd-1,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".10" fill="none"/>';
  const curA=Math.max(0,Math.min(90,CMP.angle||0));
  const curD=Math.max(0,Math.min(dmax,CMP.dist||0));
  list.forEach((rec,idx)=>{
    const p0=cmpPen(rec), col=cmpSeriesColor(idx);
    legend.push('<span><i style="background:'+col+'"></i>'+esc(rec.label)+'</span>');
    const rows=[];
    for(let j=0;j<nd;j++){
      const d=dmax*j/(nd-1), coef=cmpCoefAt(rec,d).coef;
      const vals=[];
      for(let i=0;i<na;i++) vals.push(cmpPenAt(rec,p0.v*coef,amax*i/(na-1)));
      rows.push(vals);
      let path='M';
      for(let i=0;i<na;i++) path+=(i?' L':'')+X(i,j).toFixed(1)+' '+Y(i,j,vals[i]).toFixed(1);
      g+='<path d="'+path+'" fill="none" stroke="'+col+'" stroke-opacity=".9" stroke-width="1.15"/>';
    }
    for(let i=0;i<na;i+=2){
      let path='M';
      for(let j=0;j<nd;j++) path+=(j?' L':'')+X(i,j).toFixed(1)+' '+Y(i,j,rows[j][i]).toFixed(1);
      g+='<path d="'+path+'" fill="none" stroke="'+col+'" stroke-opacity=".22" stroke-width=".8"/>';
    }
    const cj=dmax>0?curD/dmax:0, ci=amax>0?curA/amax:0;
    const dc=dmax*cj, cc=cmpCoefAt(rec,dc).coef;
    const vc=cmpPenAt(rec,p0.v*cc,curA);
    const px=ml+ci*(na-1)*dx+cj*(nd-1)*dcx;
    const py=baseY-cj*(nd-1)*dcy-vc*sz;
    g+='<circle cx="'+px.toFixed(1)+'" cy="'+py.toFixed(1)+'" r="3" fill="'+col+'" stroke="var(--viz-white)" stroke-width="1"/>';
  });
  g+='<text x="'+(X(0,0)+2).toFixed(1)+'" y="'+(Y(0,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">0°</text>';
  g+='<text x="'+(X(na-1,0)+2).toFixed(1)+'" y="'+(Y(na-1,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">'+
    (Math.round(amax*10)/10)+'°</text>';
  g+='<text x="'+(X(0,0)-7).toFixed(1)+'" y="'+(Y(0,0,0)+4).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">0m</text>';
  g+='<text x="'+(X(0,nd-1)-7).toFixed(1)+'" y="'+(Y(0,nd-1,0)-2).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">'+
    Math.round(dmax)+'m</text>';
  g+='<text x="'+(X(0,0)).toFixed(1)+'" y="'+(Y(0,0,scaleMax)-8).toFixed(1)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".75">穿深</text>';
  const curRows=list.map((rec,idx)=>{
    const p0=cmpPen(rec), col=cmpSeriesColor(idx);
    const coef=cmpCoefAt(rec,curD).coef;
    const v=cmpPenAt(rec,p0.v*coef,curA);
    return '<span style="color:'+col+'">●</span> '+esc(rec.label)+' <b>'+cmpN(v,1)+'</b>';
  }).join(' &nbsp;·&nbsp; ');
  return '<div class="cmp-surf3d" data-cmp3d-keys="'+esc(JSON.stringify(list.map(r=>r.key)))+'" '+
    cmp3dAttrs({W,H,ml,mr,mt,mb,na,nd,az},dmax,scaleMax,amax)+'>'+
    '<div class="cmp-legend" style="margin:var(--sp-1) 0 var(--sp-2)">'+legend.join('')+'</div>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="多枚弹药穿深曲面叠加 3D 线框（可旋转，鼠标悬停读数）">'+g+'</svg>'+
    '<div class="cmp-note" style="margin:var(--sp-2) 0 0">当前 <b>距离 '+Math.round(curD)+' m · 入射角 '+cmpN(curA,1)+'°</b> 下：'+curRows+'</div>'+
    '<div class="cmp-surf3d-tip"></div></div>';
}

export /* 柱状图模式：每个 (角度,距离) 采样点画一根竖柱，柱宽可调 */
function cmpSurfaceBars(rec,dmax,scaleMax,amax,opts){
  const p0=cmpPen(rec);
  if(!p0) return '<div class="cmp-hm-na">这发没有可算的穿深，跳过柱状图</div>';
  amax=cmpNum(amax); if(!(amax>0)) amax=90;
  const g0=cmp3dGeom(opts);
  const {W,H,ml,mr,mt,mb,na,nd,dx,dcx,dcy}=g0;
  const pw=W-ml-mr, ph=H-mt-mb, baseY=mt+ph;
  const sz=ph*0.56/(scaleMax>0?scaleMax:1);
  const bw=Math.max(1,Math.min(16,cmpNum(CMP.barW)||4))*(g0.big?2:1);
  const X=(i,j)=>ml+i*dx+j*dcx;
  const Y=(i,j,v)=>baseY-j*dcy-v*sz;
  let g='';
  for(let j=0;j<nd;j++)
    g+='<path d="M'+X(0,j).toFixed(1)+' '+Y(0,j,0).toFixed(1)+' L'+X(na-1,j).toFixed(1)+' '+Y(na-1,j,0).toFixed(1)+
      '" stroke="currentColor" stroke-opacity=".08" fill="none"/>';
  for(let j=0;j<nd;j++){
    const d=dmax*j/(nd-1), coef=cmpCoefAt(rec,d).coef;
    for(let i=0;i<na;i++){
      const a=amax*i/(na-1);
      const v=cmpPenAt(rec,p0.v*coef,a);
      const px=X(i,j), py0=Y(i,j,0), py1=Y(i,j,v);
      g+='<line x1="'+px.toFixed(1)+'" y1="'+py0.toFixed(1)+'" x2="'+px.toFixed(1)+'" y2="'+py1.toFixed(1)+
        '" stroke="var(--viz-blue)" stroke-opacity=".75" stroke-width="'+bw.toFixed(1)+'" stroke-linecap="butt"/>';
    }
  }
  g+='<text x="'+(X(0,0)+2).toFixed(1)+'" y="'+(Y(0,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">0°</text>';
  g+='<text x="'+(X(na-1,0)+2).toFixed(1)+'" y="'+(Y(na-1,0,0)+15).toFixed(1)+'" text-anchor="start" font-size="9" fill="currentColor" fill-opacity=".75">'+
    (Math.round(amax*10)/10)+'°</text>';
  g+='<text x="'+(X(0,0)-7).toFixed(1)+'" y="'+(Y(0,0,0)+4).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">0m</text>';
  g+='<text x="'+(X(0,nd-1)-7).toFixed(1)+'" y="'+(Y(0,nd-1,0)-2).toFixed(1)+'" text-anchor="end" font-size="9" fill="currentColor" fill-opacity=".75">'+
    Math.round(dmax)+'m</text>';
  g+='<text x="'+(X(0,0)).toFixed(1)+'" y="'+(Y(0,0,scaleMax)-8).toFixed(1)+'" text-anchor="middle" font-size="9" fill="currentColor" fill-opacity=".75">穿深</text>';
  return '<div class="cmp-surf3d" data-cmp3d-key="'+esc(rec.key)+'" data-barmode="1" '+cmp3dAttrs(g0,dmax,scaleMax,amax)+'>'+
    '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="角度×距离穿深 柱状图（柱宽可调）">'+g+'</svg>'+
    '<div class="cmp-surf3d-tip"></div></div>';
}

export function cmpSurfSection(cols,dmax){
  const pens=cols.map(r=>cmpPen(r));
  let scaleMax=0;
  for(const p of pens) if(p) scaleMax=Math.max(scaleMax,p.v);
  if(!(scaleMax>0)) return '';
  const mode=String(CMP.surfMode||'3d');
  const dax0=cmpNum(CMP.surfD);
  const aax0=cmpNum(CMP.surfA);
  const dax=(dax0>0)?Math.min(CMP_DIST_CAP,Math.max(100,dax0)):dmax;
  const aax=(aax0>=10)?Math.min(90,aax0):90;
  const grid=Math.max(5,Math.min(30,parseInt(CMP.gridN||13,10)||13));
  const bw=Math.max(1,Math.min(16,cmpNum(CMP.barW)||4));
  const panels=cols.map((r,i)=>{
    let body;
    if(mode==='heat') body=cmpHeatmap(r,dax,scaleMax,aax);
    else if(mode==='bar') body=cmpSurfaceBars(r,dax,scaleMax,aax);
    else body=cmpSurface3d(r,dax,scaleMax,aax);
    const big=(mode!=='heat')
      ?'<button type="button" class="sm" data-cmp-big="'+esc(r.key)+'" title="在独立大窗口中查看这张图">放大</button>'
      :'';
    return '<div class="cmp-surf"><div class="cmp-surf-t">'+esc(r.label)+
      (pens[i]?' <span class="tag">'+esc(pens[i].src==='LO'?'LO mm':'德马尔指数')+'</span>':'')+
      '<span class="sp"></span>'+big+
      '</div>'+body+'</div>';
  }).join('');
  const overlay=(mode==='3d'&&cols.length>1)
    ? '<div class="cmp-surf cmp-surf-wide"><div class="cmp-surf-t">叠加对比（全部选中弹药 · 同一坐标系）'+
      '<span class="sp"></span><button type="button" class="sm" data-cmp-big="__overlay__" title="在独立大窗口中查看">放大</button></div>'+
      cmpSurface3dOverlay(cols,dax,scaleMax,aax)+'</div>'
    : '';
  const modeBtn=(m,label)=>'<button type="button" class="sm'+(mode===m?' on':'')+'" data-cmp-mode="'+m+'">'+label+'</button>';
  return '<div class="cmp-sect"><h4>穿深曲面 / 柱状图（角度 × 距离） <span class="sub">'+
    (mode==='heat'?'热力图':(mode==='bar'?'柱状图（柱宽可调）':'3D 线框'))+
    '</span><span class="sp"></span>'+
    modeBtn('3d','3D 线框')+modeBtn('bar','柱状图')+modeBtn('heat','热力图')+
    (mode!=='heat'?('<span class="cmp-axctl" title="采样格栅密度（角度×距离的采样点数）">格栅 '+
      '<input type="number" data-cmp-grid min="5" max="30" step="1" value="'+grid+'" aria-label="格栅密度"></span>'):'')+
    (mode==='bar'?('<span class="cmp-axctl" title="柱宽（SVG 像素）">柱宽 '+
      '<input type="number" data-cmp-barw min="1" max="16" step="1" value="'+bw+'" aria-label="柱宽"></span>'):'')+
    (mode!=='heat'?('<span class="cmp-axctl" title="绕竖直轴旋转视图（也可用按钮）">视角 '+
      '<button type="button" class="sm" data-cmp-rotate="ccw" aria-label="向左转">↺</button>'+
      '<button type="button" class="sm" data-cmp-rotate="cw" aria-label="向右转">↻</button>'+
      '<button type="button" class="sm" data-cmp-rotate="reset">重置</button></span>'):'')+
    '<span class="cmp-axctl" title="图轴范围可自由调整（只影响这张曲面图；距离 100~'+CMP_DIST_CAP+'m，角度 10~90°）">图轴：'+
      '距离 0~<input type="number" data-cmp-axd min="100" max="'+CMP_DIST_CAP+'" step="100" value="'+Math.round(dax)+'" aria-label="曲面图距离上限（米）">m · '+
      '角度 0~<input type="number" data-cmp-axa min="10" max="90" step="5" value="'+Math.round(aax*10)/10+'" aria-label="曲面图角度上限（度）">°'+
    '</span></h4>'+
    '<div class="cmp-surf-grid">'+panels+overlay+'</div>'+
    '<div class="cmp-note">z = 等效穿深，x = 入射角（0°~'+cmpN(aax,0)+'°），y = 距离（上限 '+Math.round(dax)+'m）。'+
    '穿深 = 标称 × hitpower系数(距离) ÷ M(角度；M 来自游戏 slope_effect 表，没有该表的弹回退 cos)。'+
    (mode==='heat'?'':'<b>鼠标悬停可读点值</b>（读数固定在右上角）；「放大」开大窗口，↺/↻ 旋转视角。')+
    '</div></div>';
}

export /* 3D 曲面鼠标读数：把等距投影反解到最近的网格点，显示该点 距离 / 入射角 / 等效穿深。
 * 投影参数与 cmpSurface3d 保持一致（W/H/ml/mr/mt/mb/na/nd + dx/djx/djy/sz）。 */
function bindCmp3dHover(){
  const wraps=$$('.cmp-surf3d');
  for(const wrap of wraps){
    if(wrap.dataset.cmp3dBound) continue;
    wrap.dataset.cmp3dBound='1';
    const svg=wrap.querySelector('svg');
    const tip=wrap.querySelector('.cmp-surf3d-tip');
    // 单发：data-cmp3d-key；叠加：data-cmp3d-keys（JSON 数组）
    let keys=[];
    try{
      if(wrap.dataset.cmp3dKeys) keys=JSON.parse(wrap.dataset.cmp3dKeys)||[];
    }catch(e){ keys=[]; }
    if(!keys.length&&wrap.dataset.cmp3dKey) keys=[wrap.dataset.cmp3dKey];
    const items=keys.map((k,i)=>{
      const rec=CMP.recs.get(k), p0=rec?cmpPen(rec):null;
      return (rec&&p0)?{rec,p0,color:cmpSeriesColor(i)}:null;
    }).filter(Boolean);
    if(!svg||!tip||!items.length) continue;
    const dmax=cmpNum(wrap.dataset.dmax)||1;
    const smax=cmpNum(wrap.dataset.smax)||1;
    const amax=cmpNum(wrap.dataset.amax)||90;
    const W=cmpNum(wrap.dataset.w)||392, H=cmpNum(wrap.dataset.h)||262;
    const ml=cmpNum(wrap.dataset.ml)||46, mr=cmpNum(wrap.dataset.mr)||16;
    const mt=cmpNum(wrap.dataset.mt)||20, mb=cmpNum(wrap.dataset.mb)||28;
    const na=cmpNum(wrap.dataset.na)||17, nd=cmpNum(wrap.dataset.nd)||13;
    const yaw=cmpNum(wrap.dataset.yaw);
    const pw=W-ml-mr, ph=H-mt-mb;
    const dx=pw*0.58/(na-1), djx0=pw*0.30/(nd-1), djy0=ph*0.34/(nd-1);
    const R=Math.hypot(djx0,djy0);
    const az=isFinite(yaw)?yaw:Math.atan2(djy0,djx0);
    const djx=R*Math.cos(az), djy=R*Math.sin(az);
    const sz=ph*0.56/(smax>0?smax:1);
    const baseY=mt+ph;
    const pick=ev=>{
      const r=svg.getBoundingClientRect();
      if(!r.width||!r.height) return null;
      const vb=svg.viewBox.baseVal;
      const mx=vb.x+(ev.clientX-r.left)*vb.width/r.width;
      const my=vb.y+(ev.clientY-r.top)*vb.height/r.height;
      let best=null;
      for(const item of items){
        for(let j=0;j<nd;j++){
          const d=dmax*j/(nd-1);
          const coef=cmpCoefAt(item.rec,d).coef;
          for(let i=0;i<na;i++){
            const a=amax*i/(na-1);
            const v=cmpPenAt(item.rec,item.p0.v*coef,a);
            const px=ml+i*dx+j*djx, py=baseY-j*djy-v*sz;
            const dd=(px-mx)*(px-mx)+(py-my)*(py-my);
            if(!best||dd<best.dd) best={dd,a,d,coef,v,item};
          }
        }
      }
      if(!best||best.dd>24*24) return null;
      return best;
    };
    const move=ev=>{
      const best=pick(ev);
      if(!best){ tip.style.display='none'; return; }
      if(items.length>1){
        // 叠加图：同一个 (距离, 角度) 坐标下，把所有选中弹药的穿深一起列出来
        const rows=items.map(it=>{
          const cf=cmpCoefAt(it.rec,best.d).coef;
          return {it,cf,v:cmpPenAt(it.rec,it.p0.v*cf,best.a)};
        }).sort((a,b)=>b.v-a.v);
        tip.innerHTML='<b>叠加对比 · '+items.length+' 发</b><br>'+
          '距离 '+Math.round(best.d)+' m · 入射角 '+cmpN(best.a,1)+'°<br>'+
          rows.map(rw=>{
            const u=(rw.it.p0.src==='LO')?' mm':'（德马尔）';
            return '<span style="color:'+(rw.it.color||'var(--viz-blue)')+'">●</span> '+esc(rw.it.rec.label)+
              '：<b>'+cmpN(rw.v,1)+u+'</b>';
          }).join('<br>')+
          '<br><span style="color:var(--dim)">点击可把「距离 / 入射角」设为该点</span>';
      }else{
        const it=best.item;
        const unit=(it.p0.src==='LO')?' mm':'（德马尔指数）';
        tip.innerHTML='<b>'+esc(it.rec.label)+'</b><br>'+
          '距离 '+Math.round(best.d)+' m · 入射角 '+cmpN(best.a,1)+'°<br>'+
          '等效穿深 <b>'+cmpN(best.v,1)+unit+'</b>'+
          '<br><span style="color:var(--dim)">＝ 标称 '+cmpN(it.p0.v,1)+' × 距离系数 '+cmpN(best.coef,2)+' ÷ M(角度)'+
          '<br>点击可把「距离 / 入射角」设为该点</span>';
      }
      // 读数框固定在图表右上角，不跟着鼠标走（否则会挡住正在看的曲面点）
      tip.style.left='auto';
      tip.style.right='6px';
      tip.style.top='6px';
      tip.style.display='block';
    };
    svg.addEventListener('mousemove',move);
    svg.addEventListener('mouseleave',()=>{ tip.style.display='none'; });
    // 点击曲面点 = 直接把当前距离 / 入射角设成该点（“用鼠标调坐标”）
    svg.addEventListener('click',ev=>{
      const best=pick(ev);
      if(!best) return;
      CMP.dist=Math.max(0,Math.min(dmax,Math.round(best.d)));
      CMP.angle=Math.max(0,Math.min(90,Math.round(best.a*10)/10));
      const dst=$('#cmp_dist'); if(dst) dst.value=String(Math.round(CMP.dist));
      const dn=$('#cmp_distn'); if(dn) dn.value=String(Math.round(CMP.dist));
      const an=$('#cmp_angn'); if(an) an.value=String(CMP.angle);
      const al=$('#cmp_ang'); if(al) al.value=String(CMP.angle);
      updateCmpAngle();
      scheduleCmpBody();
      tip.style.display='none';
    });
  }
}

export function openCmpBig(key){
  const c=cmpSurfCtx();
  if(!c) return;
  const mode=String(CMP.surfMode||'3d');
  let html='', title='';
  if(key==='__overlay__'){
    if(c.cols.length<2) return;
    html=cmpSurface3dOverlay(c.cols,c.dax,c.scaleMax,c.aax,{big:true});
    title='叠加对比 · 全部选中弹药';
  }else{
    const rec=CMP.recs.get(key);
    if(!rec) return;
    title=rec.label;
    html=(mode==='bar')?cmpSurfaceBars(rec,c.dax,c.scaleMax,c.aax,{big:true})
                       :cmpSurface3d(rec,c.dax,c.scaleMax,c.aax,{big:true});
  }
  CMP_BIG_KEY=key;
  const mask=$('#cmpBigMask'), body=$('#cmpBigBody'), t=$('#cmpBigTitle');
  if(!mask||!body) return;
  if(t) t.textContent=title+'（放大）';
  body.innerHTML='<div class="cmp-surf">'+html+'</div>';
  mask.hidden=false;
  bindCmp3dHover();
}

export function closeCmpBig(){ const m=$('#cmpBigMask'); if(m) m.hidden=true; CMP_BIG_KEY=null; }

export function cmpBigRotate(dir){
  if(dir==='reset') CMP.yaw3d=null;
  else {
    const base=(CMP.yaw3d!=null)?CMP.yaw3d:CMP_YAW0;
    CMP.yaw3d=Math.max(0.15,Math.min(1.45,base+(dir==='cw'?0.22:-0.22)));
  }
  if(CMP_BIG_KEY) openCmpBig(CMP_BIG_KEY); else renderCmpBody();
}


/* ===== 过渡期：window 别名（inline onclick / legacy 经典脚本按全局名调用）===== */
window.cmpSurface3d = cmpSurface3d;
window.cmpSurface3dOverlay = cmpSurface3dOverlay;
window.cmpSurfaceBars = cmpSurfaceBars;
window.cmpSurfSection = cmpSurfSection;
window.bindCmp3dHover = bindCmp3dHover;
window.openCmpBig = openCmpBig;
window.closeCmpBig = closeCmpBig;
window.cmpBigRotate = cmpBigRotate;
