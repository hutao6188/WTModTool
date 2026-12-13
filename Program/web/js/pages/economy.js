import { esc } from '/js/shared/dom.js';
const T=k=>((window.I18N)?I18N.t('ui.text.'+k):'');
const F=[
 ['rewardMulArcade',10994,'f','wpc'],['rewardMulHistorical',10995,'f','wpc'],['rewardMulSimulation',10996,'f','wpc'],
 ['expMul',10997,'f','wpc'],
 ['repairCostArcade',10998,'i','wpc'],['repairCostHistorical',10999,'i','wpc'],['repairCostSimulation',11000,'i','wpc'],
 ['repairCostPerMinArcade',11001,'i','wpc'],['repairCostPerMinHistorical',11002,'i','wpc'],['repairCostPerMinSimulation',11003,'i','wpc'],
 ['economicRank',11004,'i','wpc'],
 ['trainCost',11005,'i','wpc'],['reqExp',11006,'i','wpc'],['value',11007,'i','wpc'],['costGold',11008,'i','wpc'],
 ['silver',11009,'i','cat'],['research',11010,'i','cat'],['gold',11011,'i','cat']
];
export function renderEconomy(){
  const el=document.getElementById('tabbox'); if(!el) return;
  const e=(window.A&&A.economy)||{};
  const rows=F.map(([k,label,t,src])=>`<tr><td>${esc(T(label))}</td><td><input type="number" step="${t==='f'?'0.01':'1'}" data-eco="${k}" data-eco-src="${src}" value="${e[k]!=null?esc(String(e[k])):''}" style="width:120px"></td><td class="hint">${src==='wpc'?esc(T(11012)):esc(T(11013))}</td></tr>`).join('');
  el.innerHTML=`<div class="card"><h3>${esc(T(10993))} <span class="sub">${esc(T(11017))}</span></h3>
   <div class="hint">${esc(T(11018))}</div>
   <table class="tbl"><thead><tr><th>${esc(T(11014))}</th><th>${esc(T(11015))}</th><th>${esc(T(11016))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
window.renderEconomy=renderEconomy;
