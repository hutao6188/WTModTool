# 跨工具 .wttool.lock 与磁盘空间预检（fix343）

> 修复建议 5.3.6 / 5.3.5。背景：子代理配额中断留下半截补丁，root 用 `E:\DSH\team\work\wtmodtool\fix343\apply_lock_disk.py` 修正后交付。

## .wttool.lock

- 文件：`<游戏根>/.wttool.lock`，JSON：`{pid, tool, time, tsMs, started, purpose, host}`。
- 语义：
  - 自己 pid = own：acquire 放行并刷新 ts/purpose；release 只删自己 pid 的。
  - 别人 pid 且 `_pid_alive` 且未超过 6h = 活锁 → `acquire_tool_lock` 抛 RuntimeError（中文含持有者 tool/pid/time/purpose），调用方拒绝操作（未改任何文件）。
  - pid 已死或超 6h = stale → 自动接管（写 note 日志）。
- 接线点：
  - `server.main()` 启动时 acquire（失败打印并退出）；`finally` release；`/api/shutdown` 的 `_shutdown` 先 `release_tool_lock()` 再 `os._exit(0)`（os._exit 不走 finally）。
  - `/api/status.lock = tool_lock_status()` → `{held, own, stale, path, info}`。
  - `Store.install()` 首行 `W.ensure_tool_lock("install")`；`wtlib.restore()` 入口 `ensure_tool_lock("restore")`；`factory_reset(apply=True)` 在 safety 备份前 `ensure_tool_lock("factory-reset")`。
- 注意：**不要**在测试里对真实 `GAME` 调 acquire；selftest 用临时目录并临时替换 `W.GAME`。

## 磁盘预检

- `W.disk_free_bytes(path=None)`：`shutil.disk_usage(str(path or GAME)).free`，失败返回 None。
- `W.ensure_disk_space(required_bytes, label="", path=None)`：不足 → RuntimeError（中文 MB），足够返回 `{ok, required, free}`。
- 阈值（保守）：
  - install：`32MB + 2.5 × Σ(本次 edited/dropped 容器大小)`；
  - restore：`备份容器 + 当前 aces/char/lang + 64MB`；
  - factory reset：`64MB + 当前目标容器大小`。
- 都放在**写任何文件之前**（install 在拿 `_op_lock` 前、restore 在 adopt 检查前、factory 在 safety 备份前）。

## 测试

`selftest_fix343.py`：临时 GAME 上验证空/acquire/own/重复 acquire 刷新/release/stale 接管/他进程活锁拒绝/不删别人锁；磁盘不足抛错；静态接线检查（wtlib/install/server/handlers_post/status）。

## 教训

- 用脚本做多处替换时，**每次切换目标文件要重新读 `s`**；原 `patch_lock_disk.py` 忘了切回 wtlib/install.py，`assert s.count(old)==1` 报 0 才发现。
- 配额中断时先 `git status/diff` 看半截状态，再用 `py_compile` 确认引用到的 helper 是否真的存在（仅 wire 引用会 import AttributeError）。
