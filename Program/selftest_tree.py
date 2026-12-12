# -*- coding: utf-8 -*-
"""前端渲染自检：把 index.html 的 <script> 抽出来，在 Node 里用真数据跑 techTreeHtml()，
检查是否抛异常、格子/段落/连线/组角标数量是否与 layout 一致。"""
import io, json, os, re, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(ROOT, "web", "index.html")

# 1. 取真数据
units = json.loads(urllib.request.urlopen("http://127.0.0.1:8850/api/units", timeout=60).read())
tree = json.loads(urllib.request.urlopen("http://127.0.0.1:8850/api/techtree", timeout=120).read())
lay = tree["country_ussr"]["army"]
with io.open(os.path.join(ROOT, "_t_units.json"), "w", encoding="utf-8") as f:
    json.dump(units, f)
with io.open(os.path.join(ROOT, "_t_layout.json"), "w", encoding="utf-8") as f:
    json.dump(lay, f)

# 2. 抽 script
html = io.open(HTML, encoding="utf-8").read()


def external_js_text(html_text):
    """B3 之后脚本外置到 web/js/**：按 index.html 里 <script src="/js/..."> 的顺序
    再按路径排序，把它们拼进"前端源码文本"，否则这只剩下壳里的 2 小段内联脚本，
    下面的 techTreeHtml/layoutFor 都找不到（node 直接 ReferenceError）。"""
    web = os.path.join(ROOT, "web")
    js_dir = os.path.join(web, "js")
    ordered, seen = [], set()

    def _key(path):
        # 用规范化绝对路径去重：index.html 里的 "js/legacy/x.js" 和 os.walk 出来的
        # "js\\legacy\\x.js" 字符串不同，不归一化会把同一个文件拼两遍（重复声明 const）。
        return os.path.normcase(os.path.abspath(path))

    if os.path.isdir(js_dir):
        for m in re.finditer(r'<script[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']', html_text, re.I):
            src = m.group(1).strip().split("?")[0].split("#")[0]
            src = re.sub(r'^(?:\./|/)+', '', src)
            if not src.startswith("js/"):
                continue
            p = os.path.join(web, src)
            if os.path.isfile(p) and _key(p) not in seen:
                seen.add(_key(p))
                ordered.append(p)
        for base, dirs, files in os.walk(js_dir):
            for f in sorted(files):
                if f.endswith(".js"):
                    p = os.path.join(base, f)
                    if _key(p) not in seen:
                        seen.add(_key(p))
                        ordered.append(p)
    parts = []
    skipped = []
    for p in ordered:
        code = io.open(p, encoding="utf-8").read()
        # 只拼**经典脚本**：ESM 模块（顶层 import/export）不能直接塞进 node 脚本，
        # 会 SyntaxError（而且会和经典脚本重复声明 $/esc 等）。它们的语法由
        # selftest_js.py 单独用 .mjs 检查。
        if re.search(r"^\s*(?:import|export)\s", code, re.M):
            skipped.append(os.path.relpath(p, web).replace("\\", "/"))
            continue
        parts.append("\n/* ===== %s ===== */\n"
                     % os.path.relpath(p, web).replace("\\", "/"))
        parts.append(code)
    if skipped:
        print("（外置 ESM 模块跳过，由 selftest_js.py 单独检查：%s）" % ", ".join(skipped))
    return "\n".join(parts)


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


blocks = re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*\btype=)[^>]*>(.*?)</script>", html, re.S)
body = "\n".join(blocks) + "\n" + external_js_text(html)

STUB = r"""
// ---- DOM / 环境 stub（只为让脚本能在 Node 里求值） ----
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
globalThis.document={ querySelector:()=>__stub, querySelectorAll:()=>[], createElement:()=>__stub,
  getElementById:()=>__stub, getElementsByClassName:()=>[], getElementsByTagName:()=>[],
  body:__stub, head:__stub,
  documentElement:{classList:{toggle(){},add(){},remove(){},contains(){return false}}},
  addEventListener(){}, removeEventListener(){}, };
globalThis.window={ addEventListener(){}, matchMedia:()=>({matches:false}), innerWidth:1600, innerHeight:900 };
// B3 外置后的经典脚本会在顶层调 addEventListener('DOMContentLoaded', …)（浏览器全局）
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
"""

TEST = r"""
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
process.exit(0);
"""

js = STUB + "\n" + body + "\n" + TEST
harness = os.path.join(ROOT, "_t_harness.js")
io.open(harness, "w", encoding="utf-8").write(
    "globalThis.__UNITS=require('./_t_units.json');\n"
    "globalThis.__TREE=require('./_t_layout_tree.json');\n" + js)

# 单独存整棵树（country->type->layout）
with io.open(os.path.join(ROOT, "_t_layout_tree.json"), "w", encoding="utf-8") as f:
    json.dump(tree, f)

node = find_node()
if not node:
    print("找不到 node：设 WT_NODE=<node.exe 路径> 后再跑")
    sys.exit(1)
r = subprocess.run([node, harness], capture_output=True, text=True, cwd=ROOT,
                   encoding="utf-8", errors="replace")
print("=== node stdout ===")
print(r.stdout[-3000:])
if r.returncode != 0:
    print("=== node stderr ===")
    print(r.stderr[-4000:])
    sys.exit(1)
print("exit 0")
