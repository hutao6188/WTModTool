# -*- coding: utf-8 -*-
"""GH GeomNodeTree（骨架）解析：<model>_skeleton 资源。

格式（来自 wt-formats 0.1.1 源码 + Dagor 引擎，逐字节核对过 fw_190a_1_skeleton）：
    u32  dump_size（低 20 位）= 后续 dump 的字节数
    u32  count_word：低 31 位 = 节点数；bit31 = 是否 Oodle 压缩
    dump = count × 160 字节的节点记录 + 名字池（NUL 结尾字符串）
节点记录（160B，小端）：
    +0    tm    16×f32（列主序 4×4，相对父节点）
    +64   wtm   16×f32（模型空间 4×4）
    +128  children（u32 offset + u32 count，跳过不用）
    +144  parent_at  u64 = 父节点记录在 dump 内的偏移（0 = 根）
    +152  name_at    u64 = 名字字符串在 dump 内的偏移
父节点总在子节点之前；根节点 parent=None。
"""
import struct


class SkeletonError(Exception):
    pass


def parse(data):
    """解析 skeleton 资源 → {"count": n, "nodes": [{name,parent,tm,wtm,pos}]}。"""
    d = bytes(data)
    if len(d) < 8:
        raise SkeletonError("骨架太短")
    dump_size = struct.unpack_from("<I", d, 0)[0] & 0x000FFFFF
    count_word = struct.unpack_from("<I", d, 4)[0]
    count = count_word & 0x7FFFFFFF
    packed = bool(count_word & 0x80000000)
    if packed:
        raise SkeletonError("骨架是 Oodle 压缩的（本解析器只处理未压缩）")
    dump = d[8:]
    if len(dump) < dump_size or dump_size // 160 < count:
        raise SkeletonError("骨架数据被截断")
    nodes = []
    for i in range(count):
        base = i * 160
        tm = struct.unpack_from("<16f", dump, base)
        wtm = struct.unpack_from("<16f", dump, base + 64)
        parent_at = struct.unpack_from("<Q", dump, base + 144)[0]
        name_at = struct.unpack_from("<Q", dump, base + 152)[0]
        parent = None if i == 0 else (parent_at // 160 if parent_at % 160 == 0 and parent_at // 160 < i else None)
        end = dump.find(b"\x00", name_at)
        if end < 0:
            raise SkeletonError("节点 %d 名字没结束" % i)
        name = dump[name_at:end].decode("latin1")
        nodes.append({"name": name, "parent": parent, "tm": tm, "wtm": wtm,
                      "pos": (wtm[12], wtm[13], wtm[14])})
    return {"count": count, "nodes": nodes}


def find(nodes, name):
    for n in nodes:
        if n["name"] == name:
            return n
    return None
