# -*- coding: utf-8 -*-
"""fix344 自测：5.3.3 备份导出/导入 zip（临时 fake game，不碰 F:、不启 HTTP、无 GUI）.

用法：runtime\\python\\python.exe selftest_fix344.py
"""
import os
import sys
import io
import json
import time
import shutil
import hashlib
import zipfile
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wtlib as W

FAIL = []


def chk(name, cond, detail=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ((" — " + str(detail)) if detail not in ("", None) else ""))
    if not cond:
        FAIL.append(name)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    root = Path(__file__).resolve().parent
    tmp = Path(tempfile.mkdtemp(prefix="fix344_"))
    old_game, old_manifest = W.GAME, W.MANIFEST
    try:
        game = tmp / "game"
        work = game / "work"
        work.mkdir(parents=True)
        W.GAME = game
        W.MANIFEST = game / "client" / "client-build.json"
        W.MANIFEST.parent.mkdir(parents=True)
        W.MANIFEST.write_text(json.dumps({"clientVersion": "9.9.9"}), encoding="utf-8")

        # 造一份能通过 verify_backup 的备份
        b = work / "_before-test-20261220-130000"
        b.mkdir()
        aces_b = b"ACES-OLD-CONTENT" * 100
        (b / "aces.vromfs.bin").write_bytes(aces_b)
        (b / "backup.json").write_text(json.dumps({
            "toolVersion": "3.9.7", "tag": "webtool", "clientVersion": "9.9.9",
            "files": {"aces.vromfs.bin": sha(aces_b)}}), encoding="utf-8")
        (b / "changes.json").write_text(json.dumps({"schema": W.BACKUP_CHANGES_SCHEMA, "count": 0, "changes": []}), encoding="utf-8")

        # 1) export
        data, fn = W.export_backup_zip(str(b))
        chk("export：返回 bytes + 文件名 .zip", isinstance(data, bytes) and fn.endswith(".zip") and len(data) > 100, (len(data), fn))
        zf = zipfile.ZipFile(io.BytesIO(data))
        names = sorted(zf.namelist())
        chk("export：zip 含 aces/backup.json/changes.json", "aces.vromfs.bin" in names and "backup.json" in names and "changes.json" in names, names)
        chk("export：aces 内容一致", zf.read("aces.vromfs.bin") == aces_b)
        zf.close()
        try:
            W.export_backup_zip(str(work))   # 不是 _before-* → 拒绝
            chk("export：非备份目录被拒", False)
        except ValueError:
            chk("export：非备份目录被拒", True)

        # 2) import round-trip
        r = W.import_backup_zip(data, "mybackup.zip")
        d2 = Path(r.get("dir") or "")
        chk("import：解到 work/_before-import-* 且 verify.ok", r.get("ok") is True and d2.is_dir()
            and d2.name.startswith("_before-import-") and (r.get("verify") or {}).get("ok") is True, r.get("dir"))
        chk("import：文件内容一致 + backup.json 在", (d2 / "aces.vromfs.bin").read_bytes() == aces_b and (d2 / "backup.json").is_file())
        chk("import：imported.json 记了文件名/时间", (d2 / "imported.json").is_file())
        rows = [x for x in W.backups() if x["dir"] == str(d2)]
        chk("import 后 backups() 能看到新备份", len(rows) == 1 and rows[0].get("has_meta") is True, rows[:1])

        # 3) 非法 zip / zip slip
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("../evil.txt", "x")
            z.writestr("backup.json", "{}")
        try:
            W.import_backup_zip(buf.getvalue(), "evil.zip")
            chk("zip slip 被拒", False)
        except ValueError as e:
            chk("zip slip 被拒", "非法路径" in str(e) or ".." in str(e), str(e)[:80])
        outside = work / ".." / "evil.txt"
        chk("zip slip：没有写出目录外的 evil 文件", not (game / "evil.txt").exists() and not (work / "evil.txt").exists())

        try:
            W.import_backup_zip(b"not a zip", "bad.zip")
            chk("坏 zip 被拒", False)
        except ValueError:
            chk("坏 zip 被拒", True)

        buf2 = io.BytesIO()
        with zipfile.ZipFile(buf2, "w") as z:
            z.writestr("foo.txt", "hi")
        try:
            W.import_backup_zip(buf2.getvalue(), "nobackup.zip")
            chk("无 backup.json/client-build.json 被拒", False)
        except ValueError as e:
            chk("无 backup.json/client-build.json 被拒", "不是备份包" in str(e), str(e)[:60])

        # 校验不符的包 → 拒绝并清掉目录
        bad = io.BytesIO()
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("aces.vromfs.bin", b"TAMPERED")
            z.writestr("backup.json", json.dumps({"clientVersion": "9.9.9", "files": {"aces.vromfs.bin": sha(aces_b)}}))
        before = set(p.name for p in work.glob("_before-import-*"))
        try:
            W.import_backup_zip(bad.getvalue(), "tampered.zip")
            chk("摘要不符的包被拒", False)
        except ValueError as e:
            chk("摘要不符的包被拒", "校验失败" in str(e), str(e)[:70])
        after = set(p.name for p in work.glob("_before-import-*"))
        chk("校验失败不留 _before-import-* 残目录", before == after, (before, after))

        # 4) 路由与静态接线
        rs = (root / "app/webapi/routes.py").read_text(encoding="utf-8")
        gs = (root / "app/webapi/handlers_get.py").read_text(encoding="utf-8")
        ps = (root / "app/webapi/handlers_post.py").read_text(encoding="utf-8")
        js = (root / "web/js/legacy/03-app-main.js").read_text(encoding="utf-8")
        chk("routes：GET /api/backups/export + POST /api/backups/import",
            "/api/backups/export" in rs and "_route_get_backup_export" in rs
            and "/api/backups/import" in rs and "_route_post_backup_import" in rs)
        chk("handlers：export/import 定义存在", "def _route_get_backup_export" in gs and "def _route_post_backup_import" in ps)
        chk("UI：导出/导入按钮 + 处理函数", "data-export=" in js and "data-import" in js and "/api/backups/export?dir=" in js and "/api/backups/import" in js)
    finally:
        W.GAME = old_game
        W.MANIFEST = old_manifest
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n====", "全部通过" if not FAIL else ("失败 %d: %s" % (len(FAIL), FAIL)), "====")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
