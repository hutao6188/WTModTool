# -*- coding: utf-8 -*-
"""解码 collision 的「名字 → 节点」映射与逐板元数据（三角形数/bbox）。

关键突破（本轮实测钉死）：
  * 节点表 198×48 的第 [11] 个 u32 = **名字池内偏移 + 1**（不是顶点数）。
    名字池从 0x39E46 起，NUL 分隔 198 个 `_dm` 名字；[11]=offset+1 直接把
    每条按 bbox 体积降序的节点记录绑定回 DamageParts 部件名。
  * 第 [0] 个 u32 = 索引字节数 = 6 × 三角数（uint16 索引，3×2 字节/三角）。
  * 第 [4..9] = 6 个 float = modelBBox (min,max)，即世界 bbox。
"""
import struct


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def decode_meta(data):
    """返回 {名字: {node, triangles, bbox, type, physMatId}}，只读不落盘。"""
    b = data
    num_nodes = u32(b, 0x40)
    name_pool = 0x39E46
    name_pool_size = u32(b, 0x64)
    # 名字池 -> {offset: name}
    names = {}
    o = name_pool
    while o < name_pool + name_pool_size:
        e = b.find(b"\0", o, name_pool + name_pool_size)
        if e < 0:
            e = name_pool + name_pool_size
        names[o - name_pool] = b[o:e].decode("latin-1")
        o = e + 1
    node_table = 0x6A0
    out = {}
    for i in range(num_nodes):
        off = node_table + i * 48
        w = struct.unpack_from("<12I", b, off)
        idx_bytes = w[0]
        typ = w[1]
        mat = w[2]
        bbox = struct.unpack_from("<6f", b, off + 16)
        name_off = w[11]
        name = names.get(name_off - 1, "??(0x%08x)" % name_off)
        out[name] = {
            "node": i,
            "triangles": idx_bytes // 6,
            "indexBytes": idx_bytes,
            "bbox": [list(bbox[:3]), list(bbox[3:])],
            "type": typ,
            "physMatId": None if mat == 0xFFFF else mat,
        }
    return out
