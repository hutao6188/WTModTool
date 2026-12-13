import { esc, num } from '/js/shared/dom.js';
const F=[
 ['rewardMulArcade','银币收益×（街机）','f','wpc'],['rewardMulHistorical','银币收益×（历史）','f','wpc'],['rewardMulSimulation','银币收益×（全真）','f','wpc'],
 ['expMul','研发点收益×','f','wpc'],
 ['repairCostArcade','修理费（街机）','i','wpc'],['repairCostHistorical','修理费（历史）','i','wpc'],['repairCostSimulation','修理费（全真）','i','wpc'],
 ['repairCostPerMinArcade','每分钟修理（街机）','i','wpc'],['repairCostPerMinHistorical','每分钟修理（历史）','i','wpc'],['repairCostPerMinSimulation','每分钟修理（全真）','i','wpc'],
 ['economicRank','经济等级','i','wpc'],
 ['trainCost','乘员训练费','i','wpc'],['reqExp','研发经验','i','wpc'],['value','银狮价','i','wpc'],['costGold','金币价','i','wpc'],
 ['silver','购买价 SL（catalog）','i','cat'],['research','研发 RP（catalog）','i','cat'],['gold','金币价 GE（catalog）','i','cat']
];
export function renderEconomy(){
  const el=document.getElementById('tabbox'); if(!el) return;
  const e=(window.A&&A.economy)||{};
  const rows=F.map(([k,label,t,src])=>`<tr><td>${esc(label)}</td><td><input type="number" step="${t==='f'?'0.01':'1'}" data-eco="${k}" data-eco-src="${src}" value="${e[k]!=null?esc(String(e[k])):''}" style="width:120px"></td><td class="hint">${src==='wpc'?'需安装':'直接生效'}</td></tr>`).join('');
  el.innerHTML=`<div class="card"><h3>经济 <span class="sub">收益倍率 / 修理 / 经济等级 / 购买价</span></h3>
   <div class="hint">收益、修理、经济等级写在 wpcost（保存并安装后生效）；购买价写 unit-catalog（直接生效）。economicRank* 是 BR 编码，请到「权重」页改。</div>
   <table class="tbl"><thead><tr><th>字段</th><th>值</th><th>生效方式</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
window.renderEconomy=renderEconomy;
