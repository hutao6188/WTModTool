# aces 权限坏（PermissionError）与 ACL 修复/错误提示

> 2026-12-14（fix260 诊断 + fix261 a643c74）。现场：`client/aces.vromfs.bin` 当前用户 `PermissionError(13)`、`Get-Acl`/`icacls` 都 Access denied；`char/lang` 正常；`client/` 目录 ACL 正常；无进程占用 → 文件 ACL 被改坏；mtime 18:42 = 游戏/安装重建 aces 时刻。

## 现场证据
- `char.vromfs.bin`/`lang.vromfs.bin` ACL（继承）：`Admin(F)/SYSTEM(F)/AuthUsers(I)(M)/Users(I)(RX)`。
- `data/client-base/2.61.0.11/aces.vromfs.bin` 正常。
- `client/aces.vromfs.bin`：`open` PermissionError，`Get-Acl`「尝试执行未经授权的操作」→ 缺当前用户/Users 可读 ACE（继承很可能被去掉，只剩 Admin/SYSTEM）。
- 可疑来源：
  - `fix_aces_acl.ps1` 旧逻辑：`takeown /f /a`（所有权→Administrators）→ `icacls /remove:g AuthUsers` → **一条 `/grant` 给 5 个 SID**（Users RX、AuthUsers RX、Admin F、SYSTEM F、当前用户 M）→ 成功才 `/inheritance:r`。5 SID 任一失败整条 grant 失败；若继承已断（旧版/上次 `/inheritance:r`）或 `$sidUser` 取自另一个管理员账户 → 显式授权没加上 + 继承已断 → 非管理员全拒；`takeown /a` 后普通权限改不回。
  - 游戏 `tools/rebuild_mod_resources.py` 注入的 `_repair_aces_acl`：`icacls /grant Users:(RX) AuthUsers:(M)`，仍不可读才 `takeown /a` + `/reset` + `/grant`；`commit()` 在 `os.replace(incoming→aces)` 之后调；若普通权限跑则 takeown/grant 全失败，incoming 的受限 ACL 被带过来。
  - `client/` 目录本身 ACL 正常（显式 `SHIFT\hutao:(F)` + 继承标准 ACE）。

## 修法（commit a643c74）
- `fix_aces_acl.ps1`：
  - 去掉 `/inheritance:r`（全文件 0 引用）；默认**只追加**：逐条 `icacls /grant`，每条查退出码：`*S-1-5-32-545:(RX)`（Users）→ `*S-1-5-11:(M)`（AuthUsers）→ `*<当前用户SID>:(M)`；
  - 追加后 `[System.IO.File]::Open(...,'Read','ReadWrite')` 自检；仍不可读才兜底 `takeown /f /a` → `icacls /reset` → 自检 → 逐条重授权 → 再自检；
  - 失败提示「右键『修复aces权限.cmd』→ 以管理员身份运行」；`takeown` 仅兜底。
- 游戏侧注入补丁 `app/core/paths.py::_ACES_ACL_FUNC`（写入 `rebuild_mod_resources.py::_repair_aces_acl`）改成同一逻辑：`whoami /user` 取当前用户 SID → 逐条 `icacls /grant`（查 returncode）→ 读自检 → 兜底 `takeown /reset` + 重授权 → 自检；不再「5 SID 一条 grant」、不改继承、不先 `/reset`。
- `_try_fix_acl`（`app/core/paths.py`）：返回 `{tried, ok, needAdmin, path, user, action, detail}`；`ok` = 脚本退出码 0 **且** `open(W.ACES,'rb').read(16)` 成功。
- `/api/fix_acl`（`handlers_post.py::_route_post_1`）：先 `_repair_aces_acl_now`；仍不可读 → `_try_fix_acl`；返回 `needAdmin/path/user/action/msg`；前端 `03-app-main.js` 的 `nrFix` 按钮在 `needAdmin` 时 toast「aces 无法读取：<路径>（当前用户 <user>）→ 需要管理员：右键『修复aces权限.cmd』→ 以管理员身份运行」。
- 错误分类（`wtlib.py` + `server.py`）：
  - `wtlib.ContainerAclError(PermissionError)`：`_read_container_bytes` 捕获 PermissionError → 抛出（含 `path`、`user`=USERDOMAIN\USERNAME）；
  - `server.py::_internal_error`：识别 `ContainerAclError` 或 aces 的 PermissionError → **503 JSON** `{ok:false, reason:"acl_denied", path, user, message, action, detail}`（不再 500「内部错误」）；
  - 前端 `_apiRaw` 遇 503+`reason` → 现有 `showNotReadyBanner(j)`（原因「权限问题」+ message/action +「修复权限」按钮）。
- 手工恢复（管理员 PowerShell）：
  `icacls "F:\...\client\aces.vromfs.bin" /grant "*S-1-5-32-545:(RX)" "*S-1-5-11:(M)"`；仍拒 → `takeown /f ... /a` + `icacls ... /reset`；或右键「修复aces权限.cmd」以管理员运行。

## 注意
- 沙箱（F: 只读）无法实跑 ps1/修复/自检；PowerShell 语法未跑 Parser；装机/重注入补丁后游戏侧 `rebuild_mod_resources.py` 才会换新逻辑。
- 错误提示前端靠 `showNotReadyBanner` 的 503 路径；`notReadyBanner` 文案在 `web/index.html`。

## 补记（2026-12-15，fix293）：同款 ACL 再次损坏 + `fix_aces_acl.ps1` 语法坏（ParserError）

- 现场：17:48:42 游戏（WOP）重建 aces 后 `client/aces.vromfs.bin` 又成 open/Get-Acl/icacls 全 Access denied（`client/` 目录 ACL 正常、`work/_before-webtool-*` 备份可读）；`/api/fix_acl` 返回 `needAdmin:true`，detail 是 `fix_aces_acl.ps1:152` `ParserError: MissingEndCurlyBrace`（中文乱码）。用户管理员手工修好后恢复（`/api/status` acesFix readable）。
- **脚本坏因**：`foreach ($f in $targets) {`（line 152）**缺闭合 `}`**（全文件 `{` 95 / `}` 94）→ 在循环体末尾（`if (-not $DryRun -and -not $grantOk) {...}` 之后）补一个 `}` 即平衡。
- **另一个坑**：`fix_aces_acl.ps1` **必须保留 UTF-8 BOM**（EF BB BF）。用文本编辑工具改它会把 BOM 剥掉 → Windows PowerShell 5.1 按 ANSI/GBK 读中文，中文串里的字节被当引号/括号，报出一串假语法错误（`[FAIL]` 被当数组索引等）。
- 修后：PS 5.1 与 PS7 `[Parser]::ParseFile` 均 OK；`-DryRun -NoPause` 正常打印将要执行的 `takeown/icacls` 命令；已同步安装目录（C:\Users\hutao\AppData\Local\WTModTool\Program\fix_aces_acl.ps1）。
- 备注：17:48 重建后只有 `mod_zbd100_zbd100` 的 aces 改动丢了（游戏 rebuild 重写了 `work/mod-runtime/assets/.../mod_zbd100_zbd100.blk`），已重勾雷达重新修好并装机；其余修复（Maus/Wiesel/Tiger 雷达、FCS effects、smoke 快照）都在。
