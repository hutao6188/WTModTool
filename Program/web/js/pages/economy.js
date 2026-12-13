import { esc } from '/js/shared/dom.js';
const T=k=>((window.I18N)?I18N.t('ui.text.'+k):'');
/* 字段表：key, i18n, 类型 f=倍率/i=整数/h=小时, 来源 wpc=wpcost(需安装)/cat=catalog(直接生效) */
const F=[
 ['rewardMulArcade',10994,'f','wpc'],['rewardMulHistorical',10995,'f','wpc'],['rewardMulSimulation',10996,'f','wpc'],
 ['expMul',10997,'f','wpc'],
 ['repairCostArcade',10998,'i','wpc'],['repairCostHistorical',10999,'i','wpc'],['repairCostSimulation',11000,'i','wpc'],
 ['repairCostFullUpgradedArcade',10998,'i','wpc'],['repairCostFullUpgradedHistorical',10999,'i','wpc'],['repairCostFullUpgradedSimulation',11000,'i','wpc'],
 ['repairCostPerMinArcade',11001,'i','wpc'],['repairCostPerMinHistorical',11002,'i','wpc'],['repairCostPerMinSimulation',11003,'i','wpc'],
 ['repairTimeHrsArcade',11035,'h','wpc'],['repairTimeHrsHistorical',11035,'h','wpc'],['repairTimeHrsSimulation',11035,'h','wpc'],
 ['economicRank',11004,'i','wpc'],
 ['trainCost',11005,'i','wpc'],['train2Cost',11005,'i','wpc'],['reqExp',11006,'i','wpc'],['value',11007,'i','wpc'],['costGold',11008,'i','wpc'],
 ['silver',11009,'i','cat'],['research',11010,'i','cat'],['gold',11011,'i','cat']
];
const fmt=(v,t)=>{
  if(v==null||v==='') return '—';
  const n=Number(v);
  if(!isFinite(n)) return String(v);
  if(t==='f') return n.toFixed(2);
  if(t==='h') return n.toFixed(2)+' h';
  return n.toLocaleString('en-US');
};
export function renderEconomy(){
  const el=document.getElementById('tabbox'); if(!el) return;
  const d=(typeof A!=='undefined'&&A)?A:(window.A||{});
  const e=(d.economy&&typeof d.economy==='object')?d.economy:{};
  const rows=F.map(([k,label,t,src])=>`<tr><td>${esc(T(label))} <span class="hint mono">${esc(k)}</span></td>
    <td><input type="number" step="${t==='f'?'0.01':(t==='h'?'0.01':'1')}" data-eco="${k}" data-eco-src="${src}" data-orig="${e[k]!=null?esc(String(e[k])):''}" value="${e[k]!=null?esc(String(e[k])):''}" placeholder="${e[k]==null?'未设置':''}" style="width:130px"></td>
    <td class="mono">${esc(fmt(e[k],t))}</td>
    <td class="hint">${src==='wpc'?esc(T(11012)):esc(T(11013))}</td></tr>`).join('');
  el.innerHTML=`<div class="card"><h3>${esc(T(10993))} <span class="sub">${esc(T(11017))}</span></h3>
   <div class="hint">${esc(T(11018))}</div>
   ${Object.keys(e).length?'':'<div class="alert info">该载具没有经济数据（MOD 载具或 wpcost 缺条目）</div>'}
   <table class="tbl"><thead><tr><th>${esc(T(11014))}</th><th>${esc(T(11015))}</th><th>显示</th><th>${esc(T(11016))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
window.renderEconomy=renderEconomy;
