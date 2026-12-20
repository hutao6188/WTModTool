# 装机异步 job 与安全取消（fix339 · 2026-12-20 · 修复建议 2.1）

## 后端
- `app/store/install_jobs.py::InstallJobMixin`（Store 基类 +server.py，懒状态）。job 内存 dict：
  `id/state(queued|running|done|failed|cancelled)/tag/stage 0..7/percent/message/steps/error/backup/result/rollback/cancelRequested/created…`；
  `JOB_TTL_SECONDS=1800`、`JOB_KEEP_MAX=40`；`job_get` 全量、`job_summary` 概要、`job_list`。
- `start_install_job(tag)`：锁内检查 active job / `self.busy` → 否则建 job + Event + 置 `busy="安装中"` + `progress=[]` + 起 daemon 线程；立刻返回 `{ok,jobId,state:'queued',job}`。
  `_run_install_job` 调 `self.install(tag, cancel_event=ev, on_progress=_prog)`；`_job_progress` 更新 steps/message/stage/percent；结束先（成功时）`draft_clear("installed")` → 再置终态/清 busy/active/event（保证轮询看到 done 时草稿已清）。
  `cancel_job(jid)`：终态 → `cancelRequested:false` 幂等；否则 set flag + `ev.set()`；不存在 → None → handler 404。
- `Store.install(tag, cancel_event=None, on_progress=None)`：lambda 同时 `self.progress.append(msg)` + on_progress；`Installer(..., cancel_event=ev)`；`rep.cancelled` → 不重试。
- `wtlib.py`：`InstallCancelled`；`Installer.__init__(..., cancel_event=None)`；`_check_cancel()` 安全点：`_preflight` 后、每个 `_build` 前、全部打包/备份前、`_backup` 后、`_install` 每个容器 `_stage_replace` 前。
  - 写前取消 → `run` 的 `except InstallCancelled` → `report.cancelled=True, ok=False, error 含取消`。
  - `_install` 中途取消 → `except BaseException` 里设 `report["cancelled"]=True`，沿用现有 `undo` 逆序 `_stage_replace` 回滚、删 manifest `.tmp`、不替换 manifest；抛 `RuntimeError("用户取消安装（已回滚 N 个文件…）")`；`run` 通用 except 保留 cancelled 标记。
  - `_install` 成功后的 `_integrity` 阶段不再检查取消（已提交，按 done 完成）。
  - 取消延迟 = 当前 `_build` 容器打包完成时间（只在边界检查）。
- `/api/install`：默认 async → `Store.start_install_job`；成功 **202** `{ok:true,jobId,state,job,draft,draftVersion}`；busy → **409** `{ok:false,busy:true,code:"busy",jobId,queuePosition:0,error,job:<summary>}`；`sync:1` → 旧同步路径 200（旧 rep 形态）。无 pending 的 modsOnly 仍 200、无改动 400。
- `/api/save install:true`：先同步 apply（内存/草稿/draftVersion），需要容器安装时默认 start job → **202** `{...rep, jobId, install:{ok:true,async:true,jobId,state,job}}`；`sync:1` → 老 200；modsOnly/direct → 老 200。`/api/save` 普通保存 job 期间 → 409 busy（baseVersion 校验之前）。
- `/api/restore`、`/api/draft`、`/api/reload`、`/api/pending`、`/api/backups/cleanup` 等 busy 分支统一 `_busy_json(store)`：`{ok:false,busy:true,code:"busy",jobId,queuePosition:0,error,job:<summary>}`。
- `GET /api/jobs/<id>` → 扁平 job（全量含 steps/result/rollback）；`GET /api/jobs` → `{ok,active,jobs}`；路由在 `routes.py` 末尾（GET prefix / POST `.../cancel`）；`_route_get_jobs` 在 handlers_get 末尾。`/api/status` 加 `job`（active 优先否则最近）＋旧 `install` 字段照旧；busy="安装中"。
- 同步兼容：`selftest_fix338.py` 的假 install 清草稿测试改传 `{"sync":1}`（原本 {} 现在会起 job）；其他 selftest 未直接打 `/api/install`；`selftest_api.py` 不涉及 install（但需 live 8850，本轮未重启未跑）。

## 前端
- `web/js/shared/install-progress.js`：
  - `runJob(jobId)`：ensureButtons → 显示 dialog → 每 550ms fetch `/api/jobs/<id>` → `paintJob`：task=`安装中 {pct}%（阶段 {stage}/7 · {message}）`（ui.text.11161），stage=阶段 x/7，pct=%；done/cancelled/failed 各自文案；终态返回 job；网络错误重试 ~20 次；`jobActive` 期间 `update(status)` 直接 return（不被 status 轮询覆盖/重开）。
  - 动态按钮 `#installCancel`（POST `/api/jobs/<id>/cancel`，期间禁用+「正在取消…」）/ `#installClose`（`panel.close()`；后台继续 toast `ui.text.11175`）。`ensureJobButtons()` 不写 index inline onclick（避免 web_surface inlineHandlers 新增）。
  - 刷新后如果 status.job 仍在 queued/running：`update(status)` 里 `ensureJobButtons` + `setJobButtons` + `jobId=aj.id`，可取消/关闭（进度走 4s status 轮询，不接管细粒度）。
  - `showJobError(job)`：`#dlg` modal：错误 textarea（可全选）+「复制错误」按钮（clipboard fallback execCommand）+ 关闭；`window.__installShowError`。
  - `window.__installRunJob=runJob`；旧 `__installProgress/Open/Close` 保留。
  - 本地函数 `esc` 重命名 `_escHtml`：否则 web_surface 认为 legacy 的 `esc(...)` 跨文件引用了 install-progress 的 esc（crossRef 未登记），会多 FAIL。
- `03-app-main.js` 安装按钮：
  1. `collectChanges` → 若 changes 非空先 `POST /api/save {changes}`（失败：toast、保留输入、不装）。
  2. `POST /api/install {tag:'webtool'}` → 202 jobId → `await window.__installRunJob(jobId)`（无模块时手工轮询 `/api/jobs/<id>` 到终态）。
  3. done 且 `job.result.ok` → 原成功逻辑：`appliedChanges=0`、清缓存（UNIT_CACHE/AMMO_CAT/CMP_LIB/CMP_POOL/RACK_LIB/V3/V3SHOWN）、成功 toast（sha/完整性/挂载/后端同步）、`loadUnits()` + 刷新当前页/载具。
  4. cancelled → toast「已取消安装… 改动仍在待安装」；failed → `__installShowError`（可复制；兜底 toast）；保存失败/启动失败 → toast。
  5. 移除旧 `/api/save install:true` 同步路径与「首败自动重试」（后端 Store.install 仍重试瞬时失败 1 次；失败后用户可再点，pending/草稿保留）。
- i18n `ui.text.11160..11176`（17 键 ×6：json + data-*.js；`check_i18n --strict` 过）。
- `check_web_surface --generate`：install-progress 新导出/内部符号、crossRefs、行数（03-app-main 2765 行仍 >2400 基线失败）→ 总 FAIL 11 = 基线；selftest_js 3 = 基线；check_arch 21 = 基线。

## 测试（selftest_fix339.py，全过）
- [A] 202 立即（0.000s）/status.busy+job/GET 字段/轮询 done/幂等/install 只 1 次/草稿清。
- [B] slow job 中：第二次 install 409 busy+jobId+queuePosition0；save、restore 409 busy+jobId；status；done 后草稿清 & calls 只 +1。
- [C] 取消：cancelRequested→cancelled、error/message、草稿保留、终态再 cancel 幂等、未知 404（GET/cancel）。
- [D] 失败（返回 ok=False / 抛异常）→ failed、error/backup/result、busy 清、草稿保留。
- [E] sync:1 → 200 旧语义、无新 job、清草稿。[F] save install:true sync:1 200 / 默认 202→poll done→清草稿。
- [G] TTL 清理。[H] 真实 Installer.run 取消（preflight 后、写前）→ cancelled、backup None。
- [I] 真实 Installer._install 中途取消：temp char/lang 假容器、SeqEvent 第 2 个容器前返回 true → char 回滚 OLD-CHAR、lang 未动、manifest 未替换、无 .tmp 残留、report.cancelled+rollback；**不碰 F:**（monkeypatch W.MANIFEST 到 temp）。
- 回归：fix336/337/338、loadout、roundtrip、schema 全过；py_compile/node --check OK。
- 未真实浏览器/HTTP 点（本轮不动 8850）；未跑 selftest_api（需 live 服务）；未真装/未写 F:。job 仅在内存（重启丢历史；进行中的安装随进程终止）。

## 关键坑 / 注意
- 竞态：`draft_clear` 必须在 job 标 done **之前**完成，否则轮询看到 done 时草稿可能还在（selftest 暴露过一次 flake）。
- `/api/install` 默认由 200 改 202（breaking for 脚本）→ `sync:1` 或 poll。
- `Store.install` 的瞬时失败重试对 `rep.cancelled` 必须立即 break，否则取消会被重试。
- `_install` 失败回滚的 `BaseException` 分支要保留 `cancelled` 标记（否则 job 会被判 failed 而不是 cancelled）。
- 给 legacy 加顶层函数会被 web_surface 当导出（需 `--generate`）；给 shared module 加本地函数也可能与 legacy 同名（如 `esc`）造成 crossRef 误报 → 改名 `_escHtml`。新按钮别用 inline onclick。
- 本轮只仓库 commit；同步安装版+重启后才能让用户看到（installed 仍 fix337）。
