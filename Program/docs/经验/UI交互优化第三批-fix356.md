# UI/交互优化第三批（fix356）：P-01 跨页联动 + P-09 按钮 busy 统一

## P-01 跨页联动
- `LINK_GROUP_TABS` + `_STALE_LINKS`：afterSave 时若组不在当前页签 → 记 stale。
- 切页签（#tabGroups / #tabs）后 `_refreshStaleLinks()`：stale 且相关 → clear + `refetchData()` → `renderTab(); updateCrumbs()`。
- `openUnit` 开头清 stale。
- 只对保存后受影响的组 refetch，不影响普通切页签的轻量渲染。

## P-09 按钮 busy
- `setBtnBusy(btn,on,text)`：busyOld/data-busy/aria-busy；off 还原。
- #btnInstall 采用（finally 不再硬编 '保存并安装到游戏'，MOD 载具文字不再被改错）。
- CSS `button[data-busy]{cursor:progress;opacity:.72}` 与 api() 自动 busy 共用。

## 还没做
- P-03 保存计数多套。
- style/hex token 化。
- 3 项既有 web_surface 遗留。
