# -*- coding: utf-8 -*-
"""pkg_local 明文件读写（MOD 载具 P2）：备份 → 文本序列化 → 原子写。"""
import os
import time
from pathlib import Path

from .blkemit import emit_text_blk, UnsupportedBlkValue


class LocalPkgError(RuntimeError):
    pass


class LocalPkg:
    SUB = "client/content/pkg_local/gameData"

    def __init__(self, game_root, work_dir=None):
        self.game = Path(game_root)
        self.root = self.game / "client" / "content" / "pkg_local" / "gameData"
        self.work = Path(work_dir) if work_dir else (self.game / "work")

    def _path(self, rel):
        rel = str(rel).replace("\\", "/").lstrip("/")
        if rel.startswith("pkg_local:"):
            rel = rel.split(":", 1)[1]
        if ".." in rel.split("/"):
            raise LocalPkgError("非法路径：%s" % rel)
        return self.root / rel

    def exists(self, rel):
        try:
            return self._path(rel).is_file()
        except LocalPkgError:
            return False

    def load(self, rel):
        from ..core import W  # 延迟导入避免循环
        p = self._path(rel)
        if not p.is_file():
            raise LocalPkgError("pkg_local 里没有文件：%s" % rel)
        return W.parse_text_blk(p.read_text(encoding="utf-8-sig", errors="replace"))

    def _backup(self, rel, raw):
        ts = time.strftime("%Y%m%d-%H%M%S")
        dst = self.work / "_mod_backups" / ts / str(rel).replace("pkg_local:", "")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(raw)
        return dst

    def put(self, rel, tree):
        p = self._path(rel)
        if not p.is_file():
            raise LocalPkgError("只能写 pkg_local 里已存在的文件：%s" % rel)
        raw = p.read_bytes()
        try:
            text = emit_text_blk(tree)
        except UnsupportedBlkValue as exc:
            raise LocalPkgError("该文件含不支持写回的 blk 类型，已拒绝写入：%s" % exc)
        bak = self._backup(rel, raw)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)
        return {"file": str(p), "backup": str(bak), "bytes": len(text)}


class LocalAces:
    """aces 门面：pkg_local 命中则读写磁盘明文，否则回落原 aces。"""

    def __init__(self, aces, game_root, work_dir=None):
        self._aces = aces
        self.local = LocalPkg(game_root, work_dir=work_dir)

    def _local_rel(self, rel):
        r = str(rel or "")
        if r.startswith("pkg_local:"):
            return r.split(":", 1)[1]
        low = r.lower()
        for pre in ("gamedata/", "acedata/", "char/"):
            pass
        if low.startswith("gamedata/"):
            return r[len("gamedata/"):]
        return None

    def load(self, rel):
        lr = self._local_rel(rel)
        if lr and self.local.exists(lr):
            return self.local.load(lr)
        return self._aces.load(rel)

    def put(self, rel, tree):
        lr = self._local_rel(rel)
        if lr and self.local.exists(lr):
            return self.local.put(lr, tree)
        return self._aces.put(rel, tree)

    def find(self, rel):
        lr = self._local_rel(rel)
        if lr and self.local.exists(lr):
            return "pkg_local:" + lr
        return self._aces.find(rel)

    def resolve(self, rel):
        lr = self._local_rel(rel)
        if lr and self.local.exists(lr):
            return "pkg_local:" + lr
        return self._aces.resolve(rel)

    def raw(self, rel):
        lr = self._local_rel(rel)
        if lr and self.local.exists(lr):
            return self.local._path(lr).read_bytes()
        return self._aces.raw(rel)

    def restore_backup(self, ts, rel):
        """从 _mod_backups/<ts>/<rel> 拷回原字节。"""
        src = self.local.work / "_mod_backups" / str(ts) / str(rel).replace("pkg_local:", "")
        dst = self.local._path(rel)
        if not src.is_file():
            raise LocalPkgError("备份不存在：%s" % src)
        dst.write_bytes(src.read_bytes())
        return {"restored": str(dst), "from": str(src)}

    def __getattr__(self, name):
        return getattr(self._aces, name)
