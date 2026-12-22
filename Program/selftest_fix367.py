# -*- coding: utf-8 -*-
"""fix367 自测（静态）：装机收尾「重开归档」时 /api/jobs 撞 503「服务未就绪」→ 前端误判安装失败.

- server.py: STORE.ready=false 期间放行 /api/jobs（只读内存 job 表）
- shared/install-progress.js: runJob 遇到 503「未就绪」当瞬时错误重试（双保险）

用法：runtime\\python\\python.exe selftest_fix367.py
"""
import sys
from pathlib import Path

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def main():
    root = Path(__file__).resolve().parent
    s = (root / "server.py").read_text(encoding="utf-8")
    chk("server.py do_GET 未就绪时放行 /api/jobs",
        '_allow_jobs = (p == "/api/jobs" or p.startswith("/api/jobs/"))' in s
        and "and not _allow_jobs)" in s)
    chk("未就绪 503 仍保留（别的接口照旧 503）", 'return self._send(503, self._not_ready_payload())' in s)

    js = (root / "web/js/shared/install-progress.js").read_text(encoding="utf-8")
    chk("install-progress.js runJob 对 503「未就绪」重试",
        "r.status === 503" in js and "未就绪" in js and "netErr < 60" in js)
    chk("不再直接 failed（保留原 failed 分支）",
        "state: 'failed', stage: 0, percent: 0, message: ''" in js)

    # 真模拟：runJob 的 fetch 首次回 503 未就绪、之后回 done → 应返回 done（不 failed）
    import subprocess, tempfile, os
    node = None
    for cand in (r"C:\Users\hutao\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe",):
        if os.path.isfile(cand):
            node = cand
    if node:
        probe = r'''
const fs=require('fs'), vm=require('vm');
let src=fs.readFileSync(process.argv[2],'utf8');
// crude ESM strip for the test: turn export async function -> function, export function -> function
src=src.replace(/^export\s+/gm,'').replace(/^import .*$/gm,'');
const document={getElementById:()=>null,querySelectorAll:()=>[],querySelector:()=>null};
const window={};
const ctx={document,window,fetch:null,setTimeout,console,Promise,encodeURIComponent};
ctx.globalThis=ctx; vm.createContext(ctx);
vm.runInContext(src, ctx);
let n=0;
ctx.fetch=async(url)=>{ n++; if(n===1){ return {ok:false,status:503,json:async()=>({error:'服务未就绪',reason:'booting'})}; } return {ok:true,status:200,json:async()=>({id:'job-1',state:'done',stage:7,percent:100})}; };
(async()=>{ const j=await ctx.runJob('job-1'); console.log(JSON.stringify({state:j&&j.state, calls:n})); })().catch(e=>{console.error(e);process.exit(1)});
'''
        tmp = Path(tempfile.gettempdir()) / "_fix367_probe.js"
        tmp.write_text(probe, encoding="utf-8")
        try:
            r = subprocess.run([node, str(tmp), str(root / "web/js/shared/install-progress.js")],
                               capture_output=True, text=True, timeout=120)
            out = (r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else ""
            ok = '"state":"done"' in out and '"calls":2' in out
            chk("runJob 模拟：第 1 次 503 未就绪 → 重试 → done（不判失败）", ok, out or (r.stderr or "")[-200:])
        except Exception as e:
            chk("runJob 模拟：第 1 次 503 未就绪 → 重试 → done（不判失败）", False, repr(e)[:200])

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
