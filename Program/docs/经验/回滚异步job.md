# 回滚异步 job（fix348，5.3.9）

## 流程

1. `POST /api/restore {dir}`（默认异步）
   - 若 `!allowAdopt`：先 `W.restore_adopt_check(dir)` 计算 adopt 差异；有 → `409 {code:'restore_adopt_required', diffs, dir}`（与旧行为一致，不启动 job）。
   - 否则 `STORE.start_restore_job(dir, allow_adopt)` → `202 {ok:true, async:true, jobId, state, job}`。
   - `sync:1` → 走旧同步分支（200）。
2. `GET /api/jobs/<id>` 轮询：`state queued/running/done/failed/cancelled`、`stage 0..7`、`percent`、`message`、`steps`、`error`、`result`（= restore 的 rep）。
3. `POST /api/jobs/<id>/cancel`：设 cancel_event。`restore()` 只在**开始写文件前**检查 cancel_event → 抛 `InstallCancelled` → job cancelled；写盘后不中断（restore 自带事务回滚/完整性）。
4. 完成后：`_run_restore_job` 关包清 edited/`ready=False; boot()`/`draft_clear('restored')`（成功时）→ job done。失败 → failed；`InstallCancelled` → cancelled。

## 进度点（wtlib.restore 的 on_progress）

- 校验备份通过：20 → 预检通过：28 → 备份当前状态…：40 → 备份完成：48 → 替换容器…：55 → 已恢复 <name>：55+6/个 → 清单已重算，完整性校验…：80 → 回滚完成：100

## 前端

备份弹窗 `button[data-restore]`：POST 后若 `j.jobId` → toast「正在回滚…」→ 每 400ms GET `/api/jobs/<id>` → 终态后用 `job.result` 当 j；done+result.ok → 成功 toast（沿用旧）。900 次×400ms 超时上限。

## 测试

`selftest_fix348.py`：fake `InstallJobMixin` store + monkeypatch `W.restore` / `W.restore_adopt_check`。
覆盖：202+jobId、done/stage7/percent100/message、steps、busy 清、draft_clear、adopt 409、allowAdopt 202、cancelled、failed、sync:1 200、静态接线（JS /api/jobs、handler start_restore_job、restore 签名、install_jobs 方法）。
`selftest_fix341` 的两处 restore 调用加 `"sync": True`（测试适配）。
