# -*- coding: utf-8 -*-
"""前端渲染自检：在 Node 里用真数据跑 techTreeHtml()/unitListHtml()，检查渲染结果与布局对账。

【ESM 化之后怎么取函数】
B4/F-ESM 起页面全部改成 ES module，函数不再是"经典脚本全局"。本脚本按
`web/js/global-api.json` 的 `symbols` 声明找到目标函数所在文件：
  * 目标函数（layoutFor/techTreeHtml/unitListHtml/setTtCollapsed/isTtCollapsed）→ 页面 ESM；
  * 它们依赖的经典全局（FILTER / TREE_COL / $ / esc …）→ legacy/03 的经典脚本。
然后把 legacy（原样）与所需 ESM 页（去掉 import/export 关键字）拼成一个 node 经典脚本：
经典脚本与 ESM 的顶层绑定在浏览器里本来就共享全局词法环境，拼在一起即可同作用域求值。
**找不到目标函数 → FAIL（不是跳过）**；渲染对账不通过 → FAIL。

用法（服务端要在跑；默认 8850，可用 tools/run_selftests_http.py 重定向到 -Base）：
    python selftest_tree.py
"""
import io
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "web")
HTML = os.path.join(WEB, "index.html")
GLOBAL_API = os.environ.get("WT_GLOBAL_API") or os.path.join(WEB, "js", "global-api.json")

# 必须能在 harness 里拿到的目标函数（缺一即 FAIL）
NEEDED_TARGETS = ("layoutFor", "techTreeHtml", "unitListHtml",
                  "setTtCollapsed", "isTtCollapsed")

# 1. 取真数据（走 8850；run_selftests 会把它重定向到 -Base）
units = json.loads(urllib.request.urlopen("http://127.0.0.1:8850/api/units", timeout=60).read())
tree = json.loads(urllib.request.urlopen("http://127.0.0.1:8850/api/techtree", timeout=120).read())
lay = tree["country_ussr"]["army"]
with io.open(os.path.join(ROOT, "_t_units.json"), "w", encoding="utf-8") as f:
    json.dump(units, f)
with io.open(os.path.join(ROOT, "_t_layout.json"), "w", encoding="utf-8") as f:
    json.dump(lay, f)
with io.open(os.path.join(ROOT, "_t_layout_tree.json"), "w", encoding="utf-8") as f:
    json.dump(tree, f)


def _read(path):
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def _strip_esm(code):
    """把 ESM 源码变成可放进经典脚本的等价代码：去掉 import，export 关键字去掉、default 改名。"""
    code = re.sub(r"^\s*import\s+[^;]*;\s*$", "", code, flags=re.M)       # import x from '...';
    code = re.sub(r"^\s*import\s*[^;]*;\s*$", "", code, flags=re.M)        # import '...';
    code = re.sub(r"^\s*export\s+default\s+", "const __esm_default__ = ", code, flags=re.M)
    code = re.sub(r"^\s*export\s+", "", code, flags=re.M)
    return code


def build_parts():
    """按 global-api.json 定位所需文件，返回 (源码段列表, 说明列表)。"""
    notes = []
    try:
        api = json.loads(_read(GLOBAL_API))
    except Exception as e:
        return [], ["读不了 global-api.json：%r" % (e,)]
    syms = api.get("symbols") or {}
    load_order = api.get("loadOrder") or []

    owners = []
    for name in NEEDED_TARGETS:
        owner = (syms.get(name) or {}).get("owner")
        if not owner:
            notes.append("global-api.json 未登记符号 %s" % name)
        elif owner not in owners:
            owners.append(owner)
    # 目标函数依赖的经典全局（$ / esc / FILTER / TREE_COL …）在 legacy/03
    if "/js/legacy/03-app-main.js" not in owners:
        owners.insert(0, "/js/legacy/03-app-main.js")

    def _order(o):
        try:
            return load_order.index(o)
        except ValueError:
            return 10 ** 6

    legacy = sorted([o for o in owners if "/legacy/" in o], key=_order)
    esm = sorted([o for o in owners if "/legacy/" not in o], key=_order)

    parts = []
    for owner in legacy + esm:
        path = os.path.join(WEB, owner.lstrip("/"))
        if not os.path.isfile(path):
            notes.append("文件不存在：%s" % owner)
            continue
        code = _read(path)
        if "/legacy/" not in owner:
            code = _strip_esm(code)
        parts.append("\n/* ===== %s ===== */\n%s" % (owner, code))
    notes.append("拼入文件：%s" % ", ".join(legacy + esm))
    return parts, notes


STUB = r"""
// ---- DOM / 环境 stub（只为让经典脚本 + 页面源码能在 Node 里求值） ----
process.on('unhandledRejection', function () { /* 页面启动期异步流程在 node 里失败不影响本自检 */ });
function mkStub(){
  const f=function(){ return p; };
  const p=new Proxy(f,{
    get:(t,k)=>{
      if(k==='length') return 0;
      if(k==='forEach') return ()=>{};
      if(k==='classList') return {toggle(){},add(){},remove(){},contains(){return false}};
      if(k===Symbol.iterator) return function*(){};
      if(k===Symbol.toPrimitive) return ()=>'';
      if(k==='toString') return ()=>'';
      if(k==='valueOf') return ()=>0;
      if(k==='then') return undefined;
      return p;
    },
    set:()=>true, apply:()=>p, has:()=>true,
  });
  return p;
}
const __stub=mkStub();
globalThis.document={ readyState:'complete', querySelector:()=>__stub, querySelectorAll:()=>[],
  createElement:()=>__stub, getElementById:()=>__stub, getElementsByClassName:()=>[],
  getElementsByTagName:()=>[], body:__stub, head:__stub,
  documentElement:{classList:{toggle(){},add(){},remove(){},contains(){return false}}, dataset:{}},
  addEventListener(){}, removeEventListener(){}, };
globalThis.window={ addEventListener(){}, matchMedia:()=>({matches:false}), innerWidth:1600, innerHeight:900 };
globalThis.addEventListener=()=>{}; globalThis.removeEventListener=()=>{};
globalThis.localStorage={ getItem:()=>null, setItem(){}, removeItem(){} };
globalThis.matchMedia=()=>({matches:false});
globalThis.fetch=async()=>({json:async()=>({})});
globalThis.requestAnimationFrame=(f)=>0;
globalThis.MutationObserver=class{ observe(){} disconnect(){} };
globalThis.IntersectionObserver=class{ observe(){} disconnect(){} };
globalThis.ResizeObserver=class{ observe(){} disconnect(){} };
globalThis.getComputedStyle=()=>({getPropertyValue:()=>''});
globalThis.setTimeout=()=>0; globalThis.clearTimeout=()=>{}; globalThis.setInterval=()=>0; globalThis.clearInterval=()=>{};
// i18n：真实页面由 /i18n/i18n.js 提供全局 I18N；本自检只需"键原样返回"
globalThis.I18N={ t:k=>k, apply(){}, lang:'zh', setLang(){} };
// B4/F-ESM 的 ready-gate：legacy/03 会 await window.__WTSHARED.whenReady
globalThis.__WTSHARED={ version:'selftest', ready:true, whenReady:Promise.resolve('selftest'),
  dom:{}, api:{}, i18n:{}, state:{}, dirty:{} };
"""

TEST = r"""
// ---- 目标函数存在性（找不到 → FAIL，不是跳过）----
const __need = ["layoutFor","techTreeHtml","unitListHtml","setTtCollapsed","isTtCollapsed"];
const __missing = __need.filter(function (n) {
  try { return typeof eval(n) !== "function"; } catch (e) { return true; }
});
if (__missing.length) {
  console.error("__TARGET_MISSING__ " + JSON.stringify(__missing));
  process.exit(2);
}

// ---- 自检 ----
UNITS = globalThis.__UNITS;
for (const k in (globalThis.__TREE||{})) { for (const t in globalThis.__TREE[k]) LAYOUTS[k+'/'+t]=globalThis.__TREE[k][t]; }
const lay = globalThis.__TREE.country_ussr.army;
FILTER.kind='tank'; FILTER.country='苏联'; FILTER.q=''; FILTER.water='全部';
const matched = layoutFor('苏联','tank');
const html = techTreeHtml(lay);
const count=(s,re)=> (s.match(re)||[]).length;
const out={
  ok:true,
  layoutFound: !!matched,
  layoutRows: lay.rows, layoutCols: lay.cols,
  htmlLen: html.length,
  cellsRendered: count(html,/class="ttv /g),
  expectedCells: lay.cells.length,
  secPlates: count(html,/class="tt-sec/g),
  rankLabels: count(html,/tt-rk/g),
  groupBadges: count(html,/class="ttg"/g),
  expectedGroups: lay.cells.filter(c=>c.group&&(c.children||[]).length>1).length,
  linesSvg: count(html,/class="tt-line"/g),
  expectedLines: lay.lines.length,
  hasSectionResearch: html.includes('可研发载具'),
  hasSectionPremium: html.includes('高级载具'),
  treeColKeys: Object.keys(TREE_COL).length,
  collapsed1: isTtCollapsed(1),
  bandIcons: count(html,/class="tt-bandicons"/g),
  arrCount: count(html,/class="tt-arr"/g),
  lineTagCount: count(html,/<line class="tt-line"/g),
  pathTagCount: count(html,/<path class="tt-line"/g),
  hasNaN: html.includes('NaN'),
  grpCardCount: count(html,/isgrp/g),
  hasGroupName: html.includes('T-34 1940/41'),
  premBands: count(html,/tt-premband/g),
  premLines: count(html,/tt-premline/g),
  rankSeps: count(html,/tt-rksep/g),
  connCards: count(html,/hasup/g),
  hasFrCols: html.includes('minmax(76px,1fr)'),
  hasTrailingCol: html.includes('24px;grid-template-rows'),
  noSvg: !html.includes('tt-svg'),
  // 列表视图 + 缩放滑块
  listHasRankHead: (()=>{ const l=unitListHtml(UNITS.filter(u=>u.kind==='tank'&&u.country==='苏联')); return l.includes('rk-head')&&l.includes('data-u'); })(),
  listItems: (()=>{ const l=unitListHtml(UNITS.filter(u=>u.kind==='tank'&&u.country==='苏联')); return count(l,/class="u /g); })(),
  rowPitch: html.includes(',66px)'),
};
console.log(JSON.stringify(out,null,1));

// 折叠场景：把 I 级折叠起来，应出现折叠图标条、I 级格子消失、总行数减少
setTtCollapsed(1,true);
const html2 = techTreeHtml(lay);
const out2={
  collapsed1Now: isTtCollapsed(1),
  bandIcons2: count(html2,/class="tt-bandicons"/g),
  cellsAfterCollapse: count(html2,/class="ttv /g),
  cellsInRank1: lay.cells.filter(c=>c.row < lay.ranksHeight[1]).length,
  rowsAfter: (html2.match(/repeat\\((\\d+),62px\\)/)||[])[1],
  linesAfter: count(html2,/class="tt-line"/g),
  allcolBtn: html2.includes('tt-allcol'),
};
console.log(JSON.stringify(out2,null,1));
setTtCollapsed(1,false);

// ---- 硬断言（历史问题：只打印数字、不断言 → 渲染坏了也 exit 0）----
// 注意：B4 后连线改成 CSS 竖线（connLen → 目标卡 hasup），不再用 SVG tt-line；
// 所以这里断言"连线条数 > 0"，不再拿 lay.lines.length 硬对（只画同列、且高/低级段不画）。
const problems=[];
if(!out.layoutFound) problems.push("layoutFound=false");
if(out.cellsRendered!==out.expectedCells) problems.push("cellsRendered="+out.cellsRendered+" != expectedCells="+out.expectedCells);
if(out.expectedLines>0 && out.connCards<=0) problems.push("布局有 "+out.expectedLines+" 条连线，但渲染没有 hasup 连线卡");
if(!out.hasSectionResearch) problems.push("缺「可研发载具」段落");
if(!out.hasSectionPremium) problems.push("缺「高级载具」段落");
if(out.hasNaN) problems.push("渲染结果含 NaN");
if(!out.listHasRankHead) problems.push("unitListHtml 缺 rk-head/data-u");
if(out.listItems<=0) problems.push("unitListHtml 没有渲染出条目");
if(!out2.collapsed1Now) problems.push("setTtCollapsed(1,true) 未生效");
if(!(out2.cellsAfterCollapse < out.cellsRendered)) problems.push("折叠后格子数未减少");
if(problems.length){
  console.error("__TREE_FAIL__ " + JSON.stringify(problems));
  process.exit(3);
}
process.exit(0);
"""


def find_node():
    """找 node：WT_NODE / PATH / DSH 运行时 / Program Files。"""
    cands = []
    env = os.environ.get("WT_NODE") or os.environ.get("DSH_NODE")
    if env:
        cands.append(env)
    from shutil import which
    w = which("node") or which("node.exe")
    if w:
        cands.append(w)
    home = os.path.expanduser("~")
    import glob as _glob
    cands += sorted(_glob.glob(os.path.join(home, ".dsh", "dsh-runtimes", "*",
                                             "dependencies", "node", "bin", "node.exe")))
    cands.append(r"C:\Program Files\nodejs\node.exe")
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def main():
    parts, notes = build_parts()
    for n in notes:
        print("  " + n)
    if not parts:
        print("FAIL：没有可拼接的前端源码（global-api.json 缺失或路径不对）")
        return 1

    js = (STUB + "\n" + "\n".join(parts) + "\n" + TEST)
    harness = os.path.join(ROOT, "_t_harness.js")
    io.open(harness, "w", encoding="utf-8").write(
        "globalThis.__UNITS=require('./_t_units.json');\n"
        "globalThis.__TREE=require('./_t_layout_tree.json');\n" + js)

    node = find_node()
    if not node:
        print("找不到 node：设 WT_NODE=<node.exe 路径> 后再跑")
        return 1
    r = subprocess.run([node, harness], capture_output=True, text=True, cwd=ROOT,
                       encoding="utf-8", errors="replace")
    print("=== node stdout ===")
    print((r.stdout or "")[-3000:])
    if r.returncode != 0:
        err = r.stderr or ""
        if "__TARGET_MISSING__" in err:
            print("FAIL：目标函数在 ESM 导出/global-api 里找不到 —— " + err.strip().splitlines()[-1])
        elif "__TREE_FAIL__" in err:
            print("FAIL：渲染对账不通过 —— " + err.strip().splitlines()[-1])
        else:
            print("=== node stderr ===")
            print(err[-4000:])
        return 1
    print("exit 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
