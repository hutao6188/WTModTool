# 备份导出 / 导入 zip（fix344，建议 5.3.3）

## 后端

- `W.export_backup_zip(dir)`：只接受 `work/_before-*`（`backup_dir_ok`）；`zipfile.ZipFile(BytesIO)` 写所有文件（相对路径），上限 512MB，成员名过 `_backup_zip_member_ok`（拒 `..` / 绝对路径 / 盘符 / NUL）；返回 `(bytes, name+".zip")`。
- `W.import_backup_zip(data, filename)`：
  - `zipfile.ZipFile(BytesIO(data))`；成员 ≤20000、解压 total ≤1GB；成员名安全；
  - 顶层必须有 `backup.json` 或 `client-build.json`；
  - 解到 `work/_before-import-<ts>/`（重名加 `-2`）；逐成员手动写（不用 extractall）；
  - 写 `imported.json`（filename/ts）；`verify_backup(dest)` 必须 ok，否则删目录 + ValueError。
- 路由：`GET /api/backups/export?dir=...`（`application/zip` + `Content-Disposition: attachment`）；`POST /api/backups/import {filename, data}`（base64/dataURL）。POST 里 busy → 409 `_busy_json`。
- `_send` 的 bytes 分支直接发字节；zip 不在 `_GZIP_TYPES` 所以不会被 gzip。

## 前端（03-app-main.js 备份弹窗）

- 每行 `data-export` 按钮 → 创建 `<a href="/api/backups/export?dir=...">` 点击触发下载。
- footer `data-import` 按钮 + 隐藏 `<input type=file id=bkImportFile accept=".zip">`；`FileReader.readAsDataURL` → `post('/api/backups/import', {filename, data})` → toast；成功 closeDlg + 重新打开备份弹窗。
- 新文案直接中文（与弹窗内其它硬编码中文一致），未加 i18n key。

## 测试

`selftest_fix344.py`（临时 fake game）：export bytes/文件名/zip 内容；非备份目录被拒；import round-trip（目录名 `_before-import-*`、verify.ok、内容一致、imported.json、backups() 可见）；zip slip（`../evil.txt`）被拒且无越界写；坏 zip；缺 backup.json；摘要不符被拒且不留残目录；routes/handlers/UI 静态。
