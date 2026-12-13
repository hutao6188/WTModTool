# -*- coding: utf-8 -*-
"""Dagor dynModel 解码 —— 载具模型（`.bin` / `_dmg` / `_xray`）。

实现依据：
  * E:\\DSH\\_wt\\ref\\wt-formats_dynmodel.rs（格式说明 + 逐字段解析，1:1 对照移植）
  * E:\\DSH\\_wt\\ref\\wt-formats_meshopt.rs（meshopt_encodeIndexSequence 解码）
  * E:\\DSH\\_wt\\ref\\wt-formats_block.rs（长度前缀块 / zstd / oodle）
  * Dagor-Asset-Explorer 的 patterns/dynModel.hexpat（交叉验证表结构）

资源头（小端）：
    0x00 u32 lodsDumpSize      0x04 u32 texCnt(=0xFFFFFFFF 表示材质在 dynModelDesc.bin)
    0x08 u32 matCnt            0x0C u32 vdataNum
    0x10 u32 vertexWord        顶点块
    ---- 之后按 vertexWord 走：
      vertexWord & 0xE0000000 == 0xC0000000  -> 打包：u32 块长(低 30 位) + 压缩体，
                                                头部长度 = vertexWord & 0x3FFF_FFFF
      vertexWord & 0xC0000000 != 0           -> zlib/lzma，不支持
      否则                                    -> 明文：vertexWord 字节的缓冲表头 + 紧随的顶点数据
    ---- 再之后：lodsDump（lodsDumpSize 字节）-> 节点名 RoNameMapEx -> 每个 LOD 的 scene，
    scene 里每个 rigid 跟一份 ShaderMesh。

顶点缓冲表（表头 +0 = 材质表，跳过 16 字节；+0x10 = 表偏移，+0x14 = 条数）
    每条 32 字节：u32 vertexCount, u32 w1, u32 w2, u32 flags, u32 declAt, u32 declCount
        stride      = w1 & 0xFF
        wide        = flags & 0x40 or (vertexCount > 65536 and not flags & 0x20)
        indexCount  = (w2 & 0x0FFF_FFFF) / (4 if wide else 2)
        flags & 0x200 -> 索引是 meshopt 打包流
    通道声明 12 字节：u32(type<<16), u32(usage), u16(index), u16(pad)
        type: 1=FLOAT2 2=FLOAT3 3=FLOAT4 4=E3DCOLOR 5=UBYTE4 6=SHORT2 7=SHORT4
              9=SHORT2N 10=SHORT4N 15=HALF2 16=HALF4
        usage: 0=POSITION 1=NORMAL 2=COLOR 3=TEXCOORD（4 起是骨骼槽/权重）

ShaderMesh（相对 dump 起点）：+0 主 elems 表(u32 at, u32 cnt)，+0x10 透明 elems 表，
    +0x20 u32，bit31 置位表示没有第二张表。
    每条 elem 48 字节：跳过 8（运行时填的 shader element），u64 material，u64 vdata，
    跳过 12（顶点区间提示），u32 firstIndex，u32 triangles，u32 baseVertex。

顶点位置：SHORT4N 走 `i16/32767 * posScale + posOffset`（posOffset/posScale 在
lodsDump 的 +0x28/+0x38），FLOAT3/FLOAT4 直接用。
法线：E3DCOLOR 在内存里是 blue,green,red,alpha，x=red, y=green, z=blue。
UV：SHORT2 单位 1/4096。
"""
import re
import struct

_E = "<"  # dynModel 资源端序："<" 基础包 / ">" MOD grp（大端）
import math

try:
    import oodle
except Exception:                                    # pragma: no cover
    oodle = None

# ---- 通道类型 / 用途
FLOAT2, FLOAT3, FLOAT4 = 1, 2, 3
E3DCOLOR, UBYTE4, SHORT2, SHORT4 = 4, 5, 6, 7
SHORT2N, SHORT4N, HALF2, HALF4 = 9, 10, 15, 16
USE_POSITION, USE_NORMAL, USE_COLOR, USE_TEXCOORD = 0, 1, 2, 3
FIRST_EXTRA_TEXCOORD = 4

FLAG_INDEX_16 = 0x20
FLAG_INDEX_32 = 0x40
FLAG_INDEX_PACKED = 0x200
TEXCOORD_UNIT = 1.0 / 4096.0
MAX_UNPACKED = 256 * 1024 * 1024

CHANNEL_BYTES = {E3DCOLOR: 4, UBYTE4: 4, SHORT2: 4, SHORT2N: 4, HALF2: 4,
                 FLOAT2: 8, SHORT4: 8, SHORT4N: 8, HALF4: 8,
                 FLOAT3: 12, FLOAT4: 16}


class DynModelError(RuntimeError):
    pass


# ==================================================================== meshopt
def decode_index_sequence(data, count, wide, partial=False):
    """meshoptimizer 的 `meshopt_encodeIndexSequence` 解码。

    格式：1 字节头 0xD0|版本(<=1)，每索引一个变长整数（7 位一组，最多 5 字节，
    低组在前），尾 4 字节。每个值 bit0 选基准寄存器，其余是 zigzag 增量。

    `partial=True` 表示只解前 `count` 个（`Buffer.ensure_indices` 只解本 LOD 用得到的
    那一段，剩下的是别的 rigid 的索引）：这时**不能**要求流被读完。
    """
    if count == 0:
        return []
    if len(data) < 1 + 4:
        raise DynModelError(f"meshopt 流太短（{len(data)} 字节）")
    body = len(data) - 1 - 4
    if body < count:
        raise DynModelError(f"meshopt 流只有 {body} 字节却要解 {count} 个索引")
    if (data[0] & 0xF0) != 0xD0 or (data[0] & 0x0F) > 1:
        raise DynModelError(f"meshopt 头字节不对：{data[0]:#x}")
    stream = data[1:1 + body]
    end = len(stream)
    out = []
    append = out.append
    at = 0
    base0 = base1 = 0
    for _ in range(count):
        value = 0
        shift = 0
        while True:
            if at >= end:
                raise DynModelError("meshopt 流提前结束")
            b = stream[at]
            at += 1
            value |= (b & 0x7F) << shift
            if b < 0x80:
                break
            shift += 7
            if shift > 28:
                raise DynModelError("meshopt 变长整数超过 5 字节")
        zig = value >> 1
        delta = (zig >> 1) ^ (-(zig & 1))
        if value & 1:
            idx = (base1 + delta) & 0xFFFFFFFF
            base1 = idx
        else:
            idx = (base0 + delta) & 0xFFFFFFFF
            base0 = idx
        append(idx if wide else (idx & 0xFFFF))
    if at != end and not partial:
        raise DynModelError(f"meshopt 流尾部有 {end - at} 字节没用完")
    return out


# ==================================================================== 块
def _u32(b, off):
    return struct.unpack_from(_E + "I", b, off)[0]


def _read_block(data, pos):
    """u32 块长(低 30 位) + 块体 -> (块体, 新位置)。"""
    if pos + 4 > len(data):
        raise DynModelError("块长字段越界")
    word = _u32(data, pos)
    ln = word & 0x3FFFFFFF
    start = pos + 4
    if start + ln > len(data):
        raise DynModelError(f"块体越界（要 {ln} 字节，只剩 {len(data) - start}）")
    return data[start:start + ln], start + ln


def _unpack_block(block):
    """zstd 帧，或 `u32 原始长度 + Oodle 流`。"""
    if block[:4] == b"\x28\xb5\x2f\xfd":
        import zstandard
        return zstandard.ZstdDecompressor().decompress(block, max_output_size=MAX_UNPACKED)
    if oodle is None:
        raise DynModelError("块不是 zstd，需要 Oodle 但 oodle.py 没导入")
    if len(block) < 5:
        raise DynModelError("压缩块太短")
    size = _u32(block, 0)
    if not (0 < size <= MAX_UNPACKED):
        raise DynModelError(f"块内原始长度不合理：{size}")
    try:
        return oodle.decompress(block)          # 块内就是 [u32 原始长度][Oodle 流]
    except Exception as e:
        raise DynModelError(f"Oodle 解压失败（{oodle.describe_block(block[4:])}）：{e}")


def _index_bytes(w1, w2, flags):
    if flags & FLAG_INDEX_PACKED:
        return (w1 >> 8) | ((w2 >> 28) << 24)
    return w2 & 0x0FFFFFFF


# ==================================================================== 顶点缓冲
class Buffer:
    __slots__ = ("vertex_count", "stride", "flags", "wide", "channels",
                 "vertices", "raw_indices", "index_count", "_indices")

    def __init__(self):
        self._indices = None

    @property
    def indices(self):
        if self._indices is None:
            raw = self.raw_indices
            if self.flags & FLAG_INDEX_PACKED:
                self._indices = decode_index_sequence(raw, self.index_count, self.wide)
            elif self.wide:
                n = len(raw) // 4
                self._indices = list(struct.unpack_from(_E + "%dI" % n, raw, 0))
            else:
                n = len(raw) // 2
                self._indices = list(struct.unpack_from(_E + "%dH" % n, raw, 0))
        return self._indices

    def ensure_indices(self, need):
        """meshopt 是顺序流，只需要解到第 need 个索引（后面的属于别的 rigid）。

        注意：局部解**不能**要求整条流被读完（`partial=True`），否则拼外观模型的
        替身时（只取几块板）会误报"流尾部有 X 字节没用完"。
        """
        if self._indices is not None or not (self.flags & FLAG_INDEX_PACKED):
            return self.indices
        if need >= self.index_count:
            return self.indices
        self._indices = decode_index_sequence(self.raw_indices, need, self.wide, partial=True)
        self.index_count = need
        return self._indices

    def __repr__(self):
        return (f"<Buffer v={self.vertex_count} stride={self.stride} "
                f"i={self.index_count} packed={bool(self.flags & FLAG_INDEX_PACKED)}>")


def read_buffers(data, payload_at):
    """解析缓冲表 + 紧随其后的顶点/索引数据。"""
    if len(data) < 24:
        raise DynModelError("顶点块太短，连表头都不够")
    table_at, count = _u32(data, 16), _u32(data, 20)
    if count > 4096:
        raise DynModelError(f"缓冲表条数不合理：{count}")
    if table_at + count * 32 > len(data):
        raise DynModelError(f"缓冲表越界（at={table_at} n={count}）")
    pos = payload_at
    out = []
    for i in range(count):
        base = table_at + i * 32
        vc, w1, w2, flags, decl_at, decl_count = struct.unpack_from(_E + "6I", data, base)
        stride = w1 & 0xFF
        wide = bool(flags & FLAG_INDEX_32) or (vc > 65536 and not (flags & FLAG_INDEX_16))
        ichunk = w2 & 0x0FFFFFFF
        index_count = ichunk // (4 if wide else 2)
        if decl_count > 64 or decl_at + decl_count * 12 > len(data):
            raise DynModelError(f"通道声明越界（buffer {i}: at={decl_at} n={decl_count}）")
        channels = []
        off = 0
        for k in range(decl_count):
            ty, usage, index = struct.unpack_from(_E + "IIH", data, decl_at + k * 12)
            ty >>= 16
            if ty not in CHANNEL_BYTES:
                raise DynModelError(f"未知通道类型 {ty}（buffer {i} 第 {k} 个）")
            channels.append({"ty": ty, "usage": usage, "index": index, "offset": off})
            off += CHANNEL_BYTES[ty]
        if off != stride:
            raise DynModelError(f"通道声明合计 {off} 字节 != stride {stride}（buffer {i}）")
        nb = vc * stride
        if pos + nb > len(data):
            raise DynModelError(f"buffer {i} 顶点越界（要 {nb}，只剩 {len(data) - pos}）")
        b = Buffer()
        b.vertex_count, b.stride, b.flags, b.wide = vc, stride, flags, wide
        b.channels, b.index_count = channels, index_count
        b.vertices = data[pos:pos + nb]
        pos += nb
        ib = _index_bytes(w1, w2, flags)
        if pos + ib > len(data):
            raise DynModelError(f"buffer {i} 索引越界（要 {ib}，只剩 {len(data) - pos}）")
        b.raw_indices = data[pos:pos + ib]
        pos += ib
        out.append(b)
    return out, pos


def read_vertex_data(data, pos, word):
    """读顶点块：返回 (buffers, 新位置)。"""
    tag = word & 0xE0000000
    if tag == 0xC0000000:
        blk, pos = _read_block(data, pos)
        head_len = word & 0x3FFFFFFF
        all_bytes = _unpack_block(blk)
        buffers, end = read_buffers(all_bytes, head_len)
        if end != len(all_bytes):
            raise DynModelError(f"顶点块解压后还剩 {len(all_bytes) - end} 字节没用到")
        return buffers, pos
    if word & 0xC0000000:
        raise DynModelError(f"顶点块用 zlib/lzma 打包（word={word:#x}），本工具没实现")
    head_len = word
    if head_len > len(data) - pos:
        raise DynModelError("明文顶点块表头越界")
    header = data[pos:pos + head_len]
    pos += head_len
    # 先按表算出负载长度，再切出来拼成一块
    table_at, count = _u32(header, 16), _u32(header, 20)
    payload = 0
    for i in range(count):
        vc, w1, w2, flags = struct.unpack_from(_E + "4I", header, table_at + i * 32)
        payload += vc * (w1 & 0xFF) + _index_bytes(w1, w2, flags)
    if pos + payload > len(data):
        raise DynModelError("明文顶点块负载越界")
    buffers, end = read_buffers(header + data[pos:pos + payload], head_len)
    return buffers, pos + payload


# ==================================================================== 名字 / mesh
def read_node_names(data, pos):
    """RoNameMapEx：u32 dumpSize + dump。dump 里 +0 名字表(u64 偏移)，+0x10 id 表(u16)。"""
    if pos + 4 > len(data):
        raise DynModelError("节点名长度字段越界")
    size = _u32(data, pos)
    pos += 4
    if size > len(data) - pos:
        raise DynModelError(f"节点名表越界（要 {size}，只剩 {len(data) - pos}）")
    dump = data[pos:pos + size]
    pos += size
    if len(dump) < 0x20:
        raise DynModelError(f"节点名表只有 {len(dump)} 字节")
    names_at, count = _u32(dump, 0), _u32(dump, 4)
    ids_at, id_count = _u32(dump, 16), _u32(dump, 20)
    if id_count != count:
        raise DynModelError(f"节点名 id 表长度 {id_count} != 名字数 {count}")
    if names_at + count * 8 > len(dump):
        raise DynModelError("节点名偏移表越界")
    if ids_at + id_count * 2 > len(dump):
        raise DynModelError("节点名 id 表越界")
    names = [""] * count
    for i in range(count):
        ptr = struct.unpack_from(_E + "Q", dump, names_at + i * 8)[0]
        nid = struct.unpack_from(_E + "H", dump, ids_at + i * 2)[0]
        if ptr >= len(dump):
            raise DynModelError(f"第 {i} 个名字偏移 {ptr} 越界（dump {len(dump)} 字节）")
        end = dump.find(b"\0", ptr)
        if end < 0:
            end = len(dump)
        names[nid] = dump[ptr:end].decode("latin-1")
    return names, pos


def read_mesh(dump, at=0):
    """ShaderMesh -> elems 列表。"""
    if at + 0x24 > len(dump):
        raise DynModelError("ShaderMesh 表头越界")
    main_at, main_cnt = struct.unpack_from(_E + "2I", dump, at)
    second_at, second_cnt = struct.unpack_from(_E + "2I", dump, at + 0x10)
    flag = _u32(dump, at + 0x20)
    tables = [(main_at, main_cnt)] if (flag & 0x80000000) else [(main_at, main_cnt), (second_at, second_cnt)]
    elems = []
    for t_at, t_cnt in tables:
        if t_cnt > 65536 or t_at + t_cnt * 48 > len(dump):
            raise DynModelError(f"elem 表越界（at={t_at} n={t_cnt} dump={len(dump)}）")
        for i in range(t_cnt):
            base = t_at + i * 48
            material = struct.unpack_from(_E + "Q", dump, base + 8)[0]
            vdata = struct.unpack_from(_E + "Q", dump, base + 16)[0]
            first, tris, base_v = struct.unpack_from(_E + "3I", dump, base + 36)
            elems.append({"material": material, "vdata": vdata, "first_index": first,
                          "triangles": tris, "base_vertex": base_v})
    return elems


# ==================================================================== 主解析
def _head_words(data):
    """把资源头（前 8 个 u32）打成一行，解码失败时跟着错误一起抛出去。"""
    ws = []
    for i in range(0, min(32, len(data) - 3), 4):
        ws.append("%08x" % struct.unpack_from(_E + "I", data, i)[0])
    return " ".join(ws)


def parse(data):
    """解析一个 dynModel 资源，返回 dict（不落盘）。失败时把资源头一起报出来。

    兼容：基础包（小端、无额外头）；MOD grp（大端，且资源数据前可能还有 32 字节
    classId/压缩头）。对候选偏移 0/32/8/16/24 逐个尝试端序+解析，取第一个成功。
    """
    global _E
    last = None
    for off in (0, 32, 8, 16, 24):
        chunk = data[off:]
        if len(chunk) < 0x18:
            continue
        try:
            _le = struct.unpack_from("<I", chunk, 0)[0]
            _be = struct.unpack_from(">I", chunk, 0)[0]
        except Exception:
            continue
        for e in (">", "<"):
            n = _be if e == ">" else _le
            if n >= len(chunk):
                continue
            _E = e
            try:
                res = _parse(chunk)
            except (DynModelError, struct.error) as exc:
                last = (off, e, exc)
                continue
            res["endian"] = "big" if e == ">" else "little"
            if off:
                res["headerOffset"] = off
            return res
    if last:
        off, e, exc = last
        raise DynModelError("%s ｜ 资源头(u32): %s" % (exc, _head_words(data)))
    raise DynModelError("资源头无法识别 ｜ 资源头(u32): %s" % (_head_words(data),))


def _parse(data):
    n = len(data)
    if n < 0x14:
        raise DynModelError(f"资源只有 {n} 字节")
    lods_size, tex_cnt, mat_cnt, vdata_num, vertex_word = struct.unpack_from(_E + "5I", data, 0)
    info = {"lods_size": lods_size, "tex_cnt": tex_cnt, "mat_cnt": mat_cnt,
            "vdata_num": vdata_num, "vertex_word": vertex_word}
    if tex_cnt != 0xFFFFFFFF:
        info["note"] = "模型自带材质表（本工具忽略材质）"
    pos = 0x14
    buffers, pos = read_vertex_data(data, pos, vertex_word)

    if pos + lods_size > n:
        raise DynModelError(f"lodsDump 越界（要 {lods_size}，只剩 {n - pos}）")
    lods_dump = data[pos:pos + lods_size]
    pos += lods_size
    if len(lods_dump) < 0x44:
        raise DynModelError(f"lodsDump 只有 {len(lods_dump)} 字节，不够放 posOffset/posScale")

    def vec3(at):
        return list(struct.unpack_from(_E + "3f", lods_dump, at))
    pos_offset, pos_scale = vec3(0x28), vec3(0x38)
    bbox_min = vec3(0x10) if len(lods_dump) >= 0x1C else [0, 0, 0]
    bbox_max = vec3(0x1C) if len(lods_dump) >= 0x28 else [0, 0, 0]

    names, pos = read_node_names(data, pos)

    table_at, lod_count = struct.unpack_from(_E + "2I", lods_dump, 0)
    if lod_count > 64 or table_at + lod_count * 16 > len(lods_dump):
        raise DynModelError(f"LOD 表越界（at={table_at} n={lod_count}）")
    lods = []
    for li in range(lod_count):
        scene_size, lrange = struct.unpack_from(_E + "I f", lods_dump, table_at + li * 16)
        if pos + scene_size > n:
            raise DynModelError(f"LOD{li} 的 scene 越界（要 {scene_size}）")
        scene = data[pos:pos + scene_size]
        pos += scene_size
        if len(scene) < 0x1C:
            raise DynModelError(f"LOD{li} 的 scene 只有 {len(scene)} 字节")
        rig_at, rig_cnt, skin_cnt = struct.unpack_from(_E + "3I", scene, 0)
        if rig_cnt > 65536 or rig_at + rig_cnt * 32 > len(scene):
            raise DynModelError(f"LOD{li} 的 rigid 表越界（at={rig_at} n={rig_cnt}）")
        rigids = []
        for ri in range(rig_cnt):
            base = rig_at + ri * 32
            mesh_size = struct.unpack_from(_E + "Q", scene, base)[0]
            node_id = _u32(scene, base + 24)
            if pos + mesh_size > n:
                raise DynModelError(f"LOD{li} rigid{ri} 的 mesh 越界（要 {mesh_size}）")
            mesh_dump = data[pos:pos + mesh_size]
            pos += mesh_size
            node = names[node_id] if node_id < len(names) else f"node{node_id}"
            rigids.append({"node": node, "node_id": node_id, "elems": read_mesh(mesh_dump)})
        lods.append({"range": lrange, "rigids": rigids, "skin_count": skin_cnt})
    return {"info": info, "buffers": buffers, "pos_offset": pos_offset,
            "pos_scale": pos_scale, "bbox": [bbox_min, bbox_max], "names": names,
            "lods": lods, "skin_vdata": None, "tail_left": n - pos}


# ==================================================================== 顶点解码
def decode_position(buf, index, pos_offset, pos_scale):
    off = index * buf.stride
    v = buf.vertices
    for ch in buf.channels:
        if ch["usage"] != USE_POSITION:
            continue
        o = off + ch["offset"]
        if ch["ty"] == SHORT4N:
            x, y, z = struct.unpack_from(_E + "3h", v, o)
            return (x / 32767.0 * pos_scale[0] + pos_offset[0],
                    y / 32767.0 * pos_scale[1] + pos_offset[1],
                    z / 32767.0 * pos_scale[2] + pos_offset[2])
        if ch["ty"] in (FLOAT3, FLOAT4):
            return struct.unpack_from(_E + "3f", v, o)
    raise DynModelError(f"buffer 没有可解的位置通道（stride={buf.stride}）")


def decode_vertex(buf, index, pos_offset, pos_scale):
    """完整顶点（位置/法线/UV0/UV1）。"""
    off = index * buf.stride
    v = buf.vertices
    out = {"pos": (0.0, 0.0, 0.0), "normal": (0.0, 0.0, 1.0), "uv": (0.0, 0.0), "uv1": (0.0, 0.0)}
    for ch in buf.channels:
        o = off + ch["offset"]
        ty, use, ix = ch["ty"], ch["usage"], ch["index"]
        if use == USE_POSITION:
            if ty == SHORT4N:
                x, y, z = struct.unpack_from(_E + "3h", v, o)
                out["pos"] = (x / 32767.0 * pos_scale[0] + pos_offset[0],
                              y / 32767.0 * pos_scale[1] + pos_offset[1],
                              z / 32767.0 * pos_scale[2] + pos_offset[2])
            elif ty in (FLOAT3, FLOAT4):
                out["pos"] = struct.unpack_from(_E + "3f", v, o)
        elif use == USE_NORMAL and ty == E3DCOLOR:
            bb, gg, rr, _aa = struct.unpack_from(_E + "4B", v, o)
            out["normal"] = (rr / 127.5 - 1.0, gg / 127.5 - 1.0, bb / 127.5 - 1.0)
        elif use == USE_TEXCOORD and ix in (0, 1):
            if ty == SHORT2:
                u, w = struct.unpack_from(_E + "2h", v, o)
                val = (u * TEXCOORD_UNIT, w * TEXCOORD_UNIT)
            elif ty == FLOAT2:
                val = struct.unpack_from(_E + "2f", v, o)
            else:
                continue
            out["uv1" if ix == 1 else "uv"] = val
    return out


# ==================================================================== 节点状态
# 一个 `_dmg` 模型里，同一块板常有两套网格：
#     ex_armor_l_02_dmg    完好（部件还在）
#     ex_armor_l_02_dstr   destroyed（被打掉 / 烧毁后的残骸）
# 游戏里这两套是**二选一**显示的：部件没坏就画 `_dmg`，坏了才画 `_dstr`。
# 把两套一起拼进同一个网格，就会得到"一半是残骸"的车 —— 用户看到的就是这个。
# 实测 WT 2.61（虎王 H：79 个节点里 52 个 `_dstr`；PzH 2000：154 个里 96 个）。
DESTROYED_SUFFIXES = ("dstr", "destroyed", "burn", "burned", "dead", "wreck")
INTACT_SUFFIXES = ("dmg",)
MODULE_SUFFIXES = ("xray",)          # `_xray` 模型里的节点：内部模块
SURFACE_SUFFIXES = ("dm",)           # DamageParts 的部件名后缀（不是模型节点后缀，留作归一化）

_SUFFIX_ORDER = ("dstr", "destroyed", "burned", "burn", "dead", "wreck",
                 "dmg", "xray", "dm")
_NODE_SUFFIX = re.compile(r"_(" + "|".join(_SUFFIX_ORDER) + r")$")


def classify_node(name, dmg_is_damaged=False):
    """模型节点名 -> (state, suffix, base)。

        state    'destroyed'（损毁后）| 'intact'（完好）
        suffix   去掉的那个后缀，没有后缀就是 None
        base     去掉后缀的名字；`ex_armor_l_02_dstr` 与 `ex_armor_l_02_dmg`
                 的 base 都是 `ex_armor_l_02`，用它可以判断"同一块板有第二套网格吗"

    后缀表（实测 WT 2.61 全部出现过的都在这）：
        _dstr      破坏后（最常见，虎王 H 52/79）
        _destroyed / _burn / _burned / _dead / _wreck   其它写法，同样算破坏后
        _dmg       完好（坦克 `<model>_dmg` 伤害模型的约定）
        _xray      内部模块模型（`<model>_xray`）的节点
        _dm        只在 DamageParts 的部件名里出现；模型节点上也见过（归一化用）

    约定是**上下文相关**的：坦克的 `<model>_dmg` 伤害模型里 `_dmg`=完好、`_dstr`=
    残骸；而**飞机的外观模型**（飞机没有 `<model>_dmg`，`<model>` 外观模型被直接
    当伤害模型用）里 `_dmg` 恰恰相反 = 损坏状态（`prop01_1_dmg` 是打坏/顺桨后的
    螺旋桨，`prop01_1` 才是完好的）。这时传 `dmg_is_damaged=True`，把 `_dmg`
    后缀归到 destroyed，好让完好/损坏两套网格按坦克那套配对逻辑二选一显示。
    """
    n = str(name or "").lower()
    m = _NODE_SUFFIX.search(n)
    if not m:
        return "intact", None, n
    suffix = m.group(1)
    if suffix in DESTROYED_SUFFIXES:
        state = "destroyed"
    elif suffix == "dmg" and dmg_is_damaged:
        state = "destroyed"
    else:
        state = "intact"
    return state, suffix, n[:m.start()]


# ==================================================================== 骨架
def parse_skeleton(data):
    """Dagor GeomNodeTree（classId 0x56F81B6D）—— 载具骨架。

    布局（实测 WT 2.61 的 `<model>_skeleton` / `<model>_dmg_skeleton`）：

        +0x00 u32  低 16 位 = 负载字节数（= 文件长 - 8），高 16 位 = flags
        +0x04 u32  节点数
        +0x08 起   节点记录 × 节点数，**每条 160 字节**
                   +0x00 16×f32  tm    （局部矩阵，Dagor 列主序，+48 是平移）
                   +0x40 16×f32  wtm   （**世界矩阵**，游戏里直接用来摆 rigid 部件）
                   +0x80 u32     refOfs
                   +0x84 u32     refCnt
                   +0x88 8 字节  跳过
                   +0x90 i32     parent（根 = -1）
                   +0x94 4 字节  跳过
                   +0x98 u32     nameOfs（相对 +0x08，指向 NUL 结尾的名字）
                   +0x9C 4 字节  尾部

    返回 {名字: wtm 16 元组}；同名只留第一个。
    """
    if len(data) < 8:
        raise DynModelError("skeleton 太短")
    node_count = struct.unpack_from(_E + "I", data, 4)[0]
    block = data[8:]
    if node_count > 65536 or node_count * 160 > len(block):
        raise DynModelError(f"骨架节点数 {node_count} 越界（只剩 {len(block)} 字节）")
    out = {}
    for i in range(node_count):
        base = i * 160
        wtm = struct.unpack_from(_E + "16f", block, base + 64)
        nofs = struct.unpack_from(_E + "I", block, base + 152)[0]
        name = ""
        if 0 < nofs < len(block):
            end = block.find(b"\0", nofs)
            name = block[nofs:end if end > 0 else nofs + 48].decode("latin-1", "replace")
        if name and name not in out:
            out[name] = wtm
    if not out:
        raise DynModelError("骨架里一个名字都没解出来")
    return out


IDENTITY = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)


def apply_tm(tm, p):
    """Dagor 列主序 4x4 乘一个点（+0..2/+4..6/+8..10 是三个基，+12..14 是平移）。"""
    x, y, z = p
    return (tm[0] * x + tm[4] * y + tm[8] * z + tm[12],
            tm[1] * x + tm[5] * y + tm[9] * z + tm[13],
            tm[2] * x + tm[6] * y + tm[10] * z + tm[14])


# ==================================================================== 渲染网格
def build_mesh(dm, lod=0, node_tm=None, max_triangles=None, skip_bases=None,
               only_bases=None, dmg_is_damaged=False):
    """把某个 LOD 的 rigid 部件拼成一个可直接喂 three.js 的网格。

    rigid 部件的顶点是**部件局部坐标**（游戏里由 skeleton 节点摆位），所以必须传
    `node_tm`（{节点名: 世界矩阵}，见 parse_skeleton）。没有对应节点的部件按
    单位矩阵处理，并在返回值里列出来。

    `skip_bases`：要跳过的部件基名集合（见 classify_node 的 base）。用来在拼
    外观模型时剔掉"伤害模型里已经有网格"的粗块，避免同一块板画两遍。
    `only_bases`：只保留这些基名（和 skip_bases 互斥，skip 优先）。
    `dmg_is_damaged`：飞机外观模型里 `_dmg` 后缀是"损坏"而非"完好"（见
    classify_node），传 True 让损坏螺旋桨等按 destroyed 处理。

    返回 dict：
        vertices: [x,y,z, ...]（float，模型空间）
        indices:  [i0,i1,i2, ...]
        submeshes:[{name, start, count, bbox, state, suffix, base, module}]
                  start/count 是 indices 的下标区间；
                  state/suffix/base 见 classify_node()（'destroyed' / 'intact'）；
                  module=True 表示这是 `_xray` 模型的内部模块节点
        bbox:     [[minx,miny,minz],[maxx,maxy,maxz]]
        untransformed: [部件名...]   ← 骨架里找不到、按单位矩阵摆的
    """
    if lod >= len(dm["lods"]):
        raise DynModelError(f"没有 LOD{lod}（共 {len(dm['lods'])} 个）")
    buffers = dm["buffers"]
    po, ps = dm["pos_offset"], dm["pos_scale"]
    L = dm["lods"][lod]
    node_tm = node_tm or {}

    # 每个 buffer 只需要解到本 LOD 用到的最大索引
    need = {}
    for r in L["rigids"]:
        rbase = classify_node(r["node"], dmg_is_damaged)[2]
        if skip_bases and rbase in skip_bases:
            continue
        if only_bases is not None and rbase not in only_bases:
            continue
        for e in r["elems"]:
            buf = buffers[e["vdata"]]
            end = e["first_index"] + e["triangles"] * 3
            need[e["vdata"]] = max(need.get(e["vdata"], 0), min(end, buf.index_count))
    for vi, n in need.items():
        buffers[vi].ensure_indices(n)

    verts = []
    idx = []
    pos_cache = []
    subs = []
    untransformed = []
    skipped = 0
    lo = [1e30] * 3
    hi = [-1e30] * 3

    for r in L["rigids"]:
        name = r["node"] or "(未命名)"
        base = classify_node(name, dmg_is_damaged)[2]
        if skip_bases and base in skip_bases:
            skipped += 1
            continue
        if only_bases is not None and base not in only_bases:
            skipped += 1
            continue
        tm = node_tm.get(r["node"])
        if tm is None:
            tm = IDENTITY
            untransformed.append(name)
        local_map = {}
        start = len(idx)

        def add(vi, vno, tm=tm, local_map=local_map):
            key = (vi, vno)
            g = local_map.get(key)
            if g is not None:
                return g
            p = apply_tm(tm, decode_position(buffers[vi], vno, po, ps))
            g = len(pos_cache)
            local_map[key] = g
            pos_cache.append(p)
            for k in range(3):
                if p[k] < lo[k]:
                    lo[k] = p[k]
                if p[k] > hi[k]:
                    hi[k] = p[k]
            return g

        for e in r["elems"]:
            vi = e["vdata"]
            if vi >= len(buffers) or e["triangles"] == 0:
                continue
            buf = buffers[vi]
            a = e["first_index"]
            b = min(a + e["triangles"] * 3, len(buf.indices))
            base = e["base_vertex"]
            for k in range(a, b):
                vno = buf.indices[k] + base
                if vno >= buf.vertex_count:
                    raise DynModelError(
                        f"部件 {r['node']} 的索引指向不存在的顶点（{vno} >= {buf.vertex_count}）")
                idx.append(add(vi, vno))
        if len(idx) == start:
            continue
        st, sfx, base = classify_node(name, dmg_is_damaged)
        subs.append({"name": name, "start": start, "count": len(idx) - start,
                     "state": st, "suffix": sfx, "base": base,
                     "module": sfx in MODULE_SUFFIXES})
        if max_triangles and len(idx) // 3 >= max_triangles:
            break

    for s in subs:
        sub_lo = [1e30] * 3
        sub_hi = [-1e30] * 3
        for k in range(s["start"], s["start"] + s["count"]):
            p = pos_cache[idx[k]]
            for j in range(3):
                if p[j] < sub_lo[j]:
                    sub_lo[j] = p[j]
                if p[j] > sub_hi[j]:
                    sub_hi[j] = p[j]
        s["bbox"] = [sub_lo, sub_hi]

    for p in pos_cache:
        verts.extend(p)
    if not subs:
        lo, hi = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    return {"vertices": verts, "indices": idx, "submeshes": subs,
            "bbox": [lo, hi], "lod": lod,
            "lod_count": len(dm["lods"]),
            "buffers": len(buffers),
            "untransformed": untransformed,
            "skipped": skipped,
            "source_vertices": sum(b.vertex_count for b in buffers)}
