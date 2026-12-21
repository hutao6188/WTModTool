# UI / 交互优化第二批（fix355）

依据 `WTModTool-UI与交互优化-交接.md` + `WTModTool-UI大优化-留档-2026-12-17.md` 的「还未做」候选。

## 做了什么

1. toast 队列（03-app-main.js）：`_TOAST_Q`，`_toastNext()`；isErr unshift 插队；相同普通提示合并；≤20 条。
2. `#clDlg` / `.cmp-big-dlg` 焦点圈定：MutationObserver（class open / hidden）+ rAF 首焦点 + Tab 循环 + 归还；放在 fix307 段之前。
3. `#saveErrBar` CSS 令牌化（index.html 新增规则，去掉 cssText/inline style）。
4. `invalidateClientCaches(why)` 集中失效 + 4 处调用（pending-change / installed ×1 / factory-reset）；附带 `window.__cacheEpoch`。
5. `tools/check_web_surface.py::read` 改 utf-8-sig（BOM）。
6. `check_web_surface --generate` 刷新清单：11 → 3 项遗留。

## 仍未做
- P-01 跨页联动：afterSave 只刷当前页签（LINK_PANEL_REFRESH 仍 if(tab===…)）。
- P-03 保存计数多套；P-09 按钮 busy/禁用统一；style/hex token 化。
- 3 项既有遗留（tech→weight；economy→shared/dom；03-app-main 行数预算）。
