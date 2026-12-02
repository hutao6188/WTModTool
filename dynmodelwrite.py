# -*- coding: utf-8 -*-
"""dynModel 资源分层写回：区域拆分 / 原样重建 / 替换顶点数据。

资源布局（见 dynmodel.py）：
  [0x00 头 0x14 字节][顶点块][lodsDump][u32 名字块长 + 名字块][各 LOD 的 scene…][尾部 4 字节]

顶点块（word 高 3 位 = 0xC）：
  [u32 块长][zstd 帧]  ← 解压后是「表头 + 缓冲表 + 通道声明 + 顶点 + 索引」
"""
import struct
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dynmodel as DM


def split_regions(res):
    """把资源切成可独立重建的区域。"""
    word = struct.unpack_from("<I", res, 0x10)[0]
    lods_size = struct.unpack_from("<I", res, 0)[0]
    pos = 0x14
    # 顶点块
    if (word & 0xE0000000) == 0xC0000000:
        blk, pos = DM._read_block(res, pos)
        vtx = {"kind": "packed", "block": blk, "head_len": word & 0x3FFFFFFF}
    else:
        head_len = word
        table_at, count = struct.unpack_from("<2I", res, pos + 16)[0:2]
        payload = 0
        for i in range(count):
            vc, w1, w2, flags = struct.unpack_from("<4I", res, pos + table_at + i * 32)
            payload += vc * (w1 & 0xFF) + DM._index_bytes(w1, w2, flags)
        vtx = {"kind": "plain", "block": res[pos:pos + head_len + payload], "head_len": head_len}
        pos += head_len + payload
    vtx["end"] = pos
    lods = res[pos:pos + lods_size]
    pos += lods_size
    nsize = struct.unpack_from("<I", res, pos)[0]
    names = res[pos + 4:pos + 4 + nsize]
    pos += 4 + nsize
    scenes = res[pos:len(res)]
    return {"head": res[:0x14], "vertex": vtx, "lods": lods,
            "names": names, "scenes": scenes}


def join_regions(parts, new_vertex_block=None):
    """按原顺序拼回资源；new_vertex_block 给定时替换顶点块体（不含块长）。"""
    out = bytearray(parts["head"])
    vtx = parts["vertex"]
    if vtx["kind"] == "packed":
        body = new_vertex_block if new_vertex_block is not None else vtx["block"]
        out += struct.pack("<I", len(body) & 0x3FFFFFFF)
        out += body
    else:
        out += new_vertex_block if new_vertex_block is not None else vtx["block"]
    out += parts["lods"]
    out += struct.pack("<I", len(parts["names"]))
    out += parts["names"]
    out += parts["scenes"]
    return bytes(out)


def unpack_vertex_payload(res):
    """解压顶点块 → (payload_bytes, parts)。payload = 表头+缓冲表+顶点+索引。"""
    parts = split_regions(res)
    vtx = parts["vertex"]
    if vtx["kind"] == "packed":
        payload = DM._unpack_block(vtx["block"])
    else:
        payload = vtx["block"]
    return payload, parts


def pack_vertex_payload(payload):
    """把 payload 打回压缩块体（zstd）。"""
    import zstandard
    return zstandard.ZstdCompressor(level=9).compress(payload)


def rebuild_passthrough(res):
    """原样重建（验证区域拆分正确）。返回新字节。"""
    parts = split_regions(res)
    return join_regions(parts)


def parse_equal(a, b):
    """两份资源解析后是否等价（节点/缓冲/LOD/顶点数）。"""
    da, db = DM.parse(a), DM.parse(b)
    return {
        "names": da["names"] == db["names"],
        "buffers": [(x.vertex_count, x.stride, x.index_count) for x in da["buffers"]]
                   == [(x.vertex_count, x.stride, x.index_count) for x in db["buffers"]],
        "lods": len(da["lods"]) == len(db["lods"]),
        "lods_size": da["info"]["lods_size"] == db["info"]["lods_size"],
    }


if __name__ == "__main__":
    import grp as G
    p = r"F:\WarThunderOffline\client\content\base\res\aircrafts\a5m.grp"
    g = G.TankGrp(p)
    for name in g.models()[:2]:
        res = g.resource(name)
        out = rebuild_passthrough(res)
        print("==", name, "len", len(res), "->", len(out),
              "| 字节相同:", out == res, "| 解析等价:", parse_equal(res, out))
        payload, _ = unpack_vertex_payload(res)
        print("   顶点块解压:", len(payload), "字节 | 重新压缩:",
              len(pack_vertex_payload(payload)), "字节")

# ============================================================ 节点重命名（原有能力）

def rename_nodes(res, mapping):
    """把模型资源里的节点按 mapping{旧名:新名} 重命名（重建名字块）。"""
    parts = split_regions(res)
    dump = parts["names"]
    if len(dump) < 0x20:
        raise ValueError("节点名块太短")
    names_at, count = struct.unpack_from("<2I", dump, 0)
    ids_at, id_count = struct.unpack_from("<2I", dump, 16)
    if id_count != count:
        raise ValueError("名字数 != id 数")
    names = [""] * count
    ids = []
    for i in range(count):
        ptr = struct.unpack_from("<Q", dump, names_at + i * 8)[0]
        e = dump.find(b"\0", ptr)
        if e < 0:
            e = len(dump)
        names[i] = dump[ptr:e].decode("latin-1")
        ids.append(struct.unpack_from("<H", dump, ids_at + i * 2)[0])
    new_names = [mapping.get(n, n) for n in names]
    if new_names == names:
        return res
    head_size = 0x20
    off_tbl_at = head_size
    id_tbl_at = off_tbl_at + count * 8
    pool_at = (id_tbl_at + count * 2 + 7) // 8 * 8
    pool = b""
    ptrs = []
    for n in new_names:
        ptrs.append(pool_at + len(pool))
        pool += n.encode("latin-1") + b"\0"
    total = pool_at + len(pool)
    nd = bytearray(total)
    struct.pack_into("<2I", nd, 0, off_tbl_at, count)
    struct.pack_into("<2I", nd, 16, id_tbl_at, count)
    for i in range(count):
        struct.pack_into("<Q", nd, off_tbl_at + i * 8, ptrs[i])
        struct.pack_into("<H", nd, id_tbl_at + i * 2, ids[i])
    nd[pool_at:pool_at + len(pool)] = pool
    parts = dict(parts)
    parts["names"] = bytes(nd)
    return join_regions(parts)