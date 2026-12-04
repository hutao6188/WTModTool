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
# ============================================================ 顶点数据替换

def buffer_offsets(payload, head_len):
    """返回每个 buffer 的顶点/索引在 payload 里的位置。"""
    table_at, count = struct.unpack_from("<2I", payload, 16)[0:2]
    pos = head_len
    out = []
    for i in range(count):
        vc, w1, w2, flags = struct.unpack_from("<4I", payload, table_at + i * 32)
        stride = w1 & 0xFF
        vb = vc * stride
        ib = DM._index_bytes(w1, w2, flags)
        out.append({"v_at": pos, "v_len": vb, "i_at": pos + vb, "i_len": ib,
                    "vertex_count": vc, "stride": stride})
        pos += vb + ib
    return out


def replace_buffer_vertices(res, idx, new_vertices):
    """替换第 idx 个 buffer 的顶点数据（长度必须一致），重压写回。"""
    payload, parts = unpack_vertex_payload(res)
    offs = buffer_offsets(payload, parts["vertex"]["head_len"])
    if idx >= len(offs):
        raise ValueError("buffer 序号越界")
    o = offs[idx]
    if len(new_vertices) != o["v_len"]:
        raise ValueError("顶点数据长度不符：要 %d，给 %d" % (o["v_len"], len(new_vertices)))
    newp = payload[:o["v_at"]] + new_vertices + payload[o["v_at"] + o["v_len"]:]
    return join_regions(parts, new_vertex_block=pack_vertex_payload(newp))


def _pos_channel(payload, table_at, idx):
    _vc, _w1, _w2, _fl, decl_at, decl_count = struct.unpack_from(
        "<6I", payload, table_at + idx * 32)
    off = 0
    for k in range(decl_count):
        ty, usage, index = struct.unpack_from("<IIH", payload, decl_at + k * 12)
        ty >>= 16
        if usage == 0:
            return off, ty
        off += DM.CHANNEL_BYTES[ty]
    return None, None


def shift_buffer_positions(res, idx, delta):
    """把某个 buffer 的顶点整体平移 (dx,dy,dz) 世界单位。"""
    payload, parts = unpack_vertex_payload(res)
    offs = buffer_offsets(payload, parts["vertex"]["head_len"])
    o = offs[idx]
    pos_offset = list(struct.unpack_from("<3f", parts["lods"], 0x28))
    pos_scale = list(struct.unpack_from("<3f", parts["lods"], 0x38))
    table_at = struct.unpack_from("<I", payload, 16)[0]
    base, ty = _pos_channel(payload, table_at, idx)
    if ty is None:
        raise ValueError("该 buffer 没有位置通道")
    buf = bytearray(payload[o["v_at"]:o["v_at"] + o["v_len"]])
    for v in range(o["vertex_count"]):
        at = v * o["stride"] + base
        if ty == DM.SHORT4N:
            x, y, z = struct.unpack_from("<3h", buf, at)
            ws = [x / 32767.0 * pos_scale[0] + pos_offset[0],
                  y / 32767.0 * pos_scale[1] + pos_offset[1],
                  z / 32767.0 * pos_scale[2] + pos_offset[2]]
            out = []
            for i in range(3):
                nw = ws[i] + delta[i]
                out.append(max(-32767, min(32767, int(round((nw - pos_offset[i]) / pos_scale[i] * 32767)))))
            struct.pack_into("<3h", buf, at, *out)
        elif ty in (DM.FLOAT3, DM.FLOAT4):
            x, y, z = struct.unpack_from("<3f", buf, at)
            struct.pack_into("<3f", buf, at, x + delta[0], y + delta[1], z + delta[2])
        else:
            raise ValueError("不支持的位置通道类型 %d" % ty)
    return replace_buffer_vertices(res, idx, bytes(buf))
# ============================================================ 可变顶点数（Blender 网格入口）

def set_buffer_vertices(res, idx, vertices, vertex_count, indices=None):
    """替换第 idx 个缓冲的顶点（**可以改变顶点数**），可选同时换索引。

    vertices : 顶点字节（必须 = vertex_count × stride）
    indices  : None=沿用原索引；否则给新的索引字节（非打包格式）
    其余缓冲/表项/LOD/材质原样保留。
    """
    payload, parts = unpack_vertex_payload(res)
    offs = buffer_offsets(payload, parts["vertex"]["head_len"])
    if idx >= len(offs):
        raise ValueError("buffer 序号越界")
    o = offs[idx]
    table_at = struct.unpack_from("<I", payload, 16)[0]
    vc, w1, w2, flags, decl_at, decl_count = struct.unpack_from(
        "<6I", payload, table_at + idx * 32)
    stride = w1 & 0xFF
    if len(vertices) != vertex_count * stride:
        raise ValueError("顶点字节数 %d != %d×%d" % (len(vertices), vertex_count, stride))
    # 索引
    if indices is None:
        index_data = payload[o["i_at"]:o["i_at"] + o["i_len"]]
        new_flags, new_w1, new_w2 = flags, w1, w2
    else:
        if flags & DM.FLAG_INDEX_PACKED:
            raise ValueError("该缓冲是 meshopt 打包索引，暂不支持换索引（只支持换顶点）")
        wide = bool(flags & DM.FLAG_INDEX_32) or (vertex_count > 65536 and not (flags & DM.FLAG_INDEX_16))
        need = len(indices)
        if wide:
            new_flags = flags | DM.FLAG_INDEX_32
            new_w2 = (w2 & 0xF0000000) | (need & 0x0FFFFFFF)
        else:
            new_flags = flags & ~DM.FLAG_INDEX_32
            new_w2 = (w2 & 0xF0000000) | (need & 0x0FFFFFFF)
        new_w1 = w1
        index_data = indices
    newp = (payload[:o["v_at"]] + vertices + index_data
            + payload[o["i_at"] + o["i_len"]:])
    p = bytearray(newp)
    struct.pack_into("<I", p, table_at + idx * 32, vertex_count)
    struct.pack_into("<I", p, table_at + idx * 32 + 4, new_w1)
    struct.pack_into("<I", p, table_at + idx * 32 + 8, new_w2)
    struct.pack_into("<I", p, table_at + idx * 32 + 12, new_flags)
    return join_regions(parts, new_vertex_block=pack_vertex_payload(bytes(p)))


def duplicate_buffer_vertices(res, idx, times=2):
    """自检用：把某个缓冲的顶点整段重复 times 次（索引不变），验证可变顶点数写回。"""
    payload, parts = unpack_vertex_payload(res)
    offs = buffer_offsets(payload, parts["vertex"]["head_len"])
    o = offs[idx]
    vbytes = payload[o["v_at"]:o["v_at"] + o["v_len"]]
    return set_buffer_vertices(res, idx, vbytes * times, o["vertex_count"] * times)
# ============================================================ 从网格数据生成顶点/索引（Blender 入口）

def encode_mesh(positions, normals, uvs, indices, channels, pos_offset, pos_scale):
    """按 buffer 通道布局把网格编码成 (顶点字节, 索引字节, vertex_count, triangles)。"""
    stride = max(ch["offset"] + DM.CHANNEL_BYTES[ch["ty"]] for ch in channels)
    vbytes = bytearray(stride * len(positions))
    for vi, (p, n, uv) in enumerate(zip(positions, normals, uvs)):
        base = vi * stride
        for ch in channels:
            ty, usage, off = ch["ty"], ch["usage"], ch["offset"]
            if usage == DM.USE_POSITION:
                if ty == DM.SHORT4N:
                    vals = []
                    for i in range(3):
                        q = (p[i] - pos_offset[i]) / pos_scale[i] * 32767.0
                        vals.append(max(-32767, min(32767, int(round(q)))))
                    struct.pack_into("<3h", vbytes, base + off, *vals)
                elif ty in (DM.FLOAT3, DM.FLOAT4):
                    struct.pack_into("<3f", vbytes, base + off, *p)
            elif usage == DM.USE_NORMAL and ty == DM.E3DCOLOR:
                r = int(round((n[0] * 0.5 + 0.5) * 255))
                g = int(round((n[1] * 0.5 + 0.5) * 255))
                b = int(round((n[2] * 0.5 + 0.5) * 255))
                vbytes[base + off:base + off + 4] = bytes((b & 255, g & 255, r & 255, 255))
            elif usage == DM.USE_TEXCOORD and ty == DM.SHORT2:
                u = max(-32768, min(32767, int(round(uv[0] * 4096))))
                v = max(-32768, min(32767, int(round(uv[1] * 4096))))
                struct.pack_into("<2h", vbytes, base + off, u, v)
    wide = len(positions) > 65535
    idx = bytearray()
    for t in indices:
        idx += struct.pack("<I" if wide else "<H", t)
    return bytes(vbytes), bytes(idx), len(positions), len(indices) // 3


def _elem_tables(md):
    """返回 mesh dump 里所有 elem 表的 (偏移, 条数)。"""
    if len(md) < 0x24:
        return []
    main_at, main_cnt = struct.unpack_from("<2I", md, 0)
    sec_at, sec_cnt = struct.unpack_from("<2I", md, 0x10)
    flag = struct.unpack_from("<I", md, 0x20)[0]
    tabs = [(main_at, main_cnt)]
    if not (flag & 0x80000000):
        tabs.append((sec_at, sec_cnt))
    return [(a, c) for a, c in tabs if c and a + c * 48 <= len(md)]


def _scan_elems(res):
    """把模型里所有 elem 的位置扫出来。

    返回 (parts, scenes_bytearray, items)；
    items = [(lod_index, node_id, abs_off, vdata, first_index, triangles), ...]
    abs_off 是 elem 表条目在 scenes 里的绝对偏移，可直接原地改。
    """
    parts = split_regions(res)
    lods = parts["lods"]
    scenes = bytearray(parts["scenes"])
    items = []
    table_at, lod_count = struct.unpack_from("<2I", lods, 0)
    pos = 0
    for li in range(lod_count):
        scene_size, _rng = struct.unpack_from("<I f", lods, table_at + li * 16)
        scene_start, scene_end = pos, pos + scene_size
        if scene_end > len(scenes) or scene_size < 0x1C:
            break
        rig_at, rig_cnt = struct.unpack_from("<2I", scenes, scene_start)
        mpos = scene_end
        for ri in range(rig_cnt):
            if rig_at + ri * 32 + 32 > scene_size:
                break
            mesh_size = struct.unpack_from("<Q", scenes, scene_start + rig_at + ri * 32)[0]
            node_id = struct.unpack_from("<I", scenes, scene_start + rig_at + ri * 32 + 24)[0]
            mstart, mend = mpos, mpos + mesh_size
            if mesh_size == 0 or mend > len(scenes):
                break
            md = bytes(scenes[mstart:mend])
            for t_at, t_cnt in _elem_tables(md):
                for k in range(t_cnt):
                    eb = t_at + k * 48
                    vd = struct.unpack_from("<Q", md, eb + 16)[0]
                    first, tris = struct.unpack_from("<2I", md, eb + 36)
                    items.append((li, node_id, mstart + eb, vd, first, tris))
            mpos = mend
        pos = mpos
    return parts, scenes, items


def _map_elems(res, fn):
    """遍历所有 elem 并允许原地修改（fn(scenes_ba, abs_off, vdata, first_index, triangles)）。"""
    parts, scenes, items = _scan_elems(res)
    for _li, _node_id, off, vd, first, tris in items:
        fn(scenes, off, vd, first, tris)
    parts = dict(parts)
    parts["scenes"] = bytes(scenes)
    return join_regions(parts)



def _patch_elem_triangles(res, vdata_idx, tris):
    """引用 vdata_idx 的 elem：第一个画 tris 个三角形，其余画 0。"""
    state = {"first": False}

    def fn(scenes, off, vd, first, t):
        if vd != vdata_idx:
            return
        if not state["first"]:
            struct.pack_into("<II", scenes, off + 36, 0, tris)
            state["first"] = True
        else:
            struct.pack_into("<I", scenes, off + 40, 0)

    return _map_elems(res, fn)


def zero_other_elems(res, keep_vdata):
    """把不引用 keep_vdata 的 elem 全部改成画 0 个三角形（整机替换用）。"""
    def fn(scenes, off, vd, first, t):
        if vd != keep_vdata:
            struct.pack_into("<I", scenes, off + 40, 0)
    return _map_elems(res, fn)


def replace_model_all(res, positions, normals, uvs, indices, buffer_idx=0, nodes=None):
    """用一份网格顶替整个模型。

    - 顶点/索引写进 buffer_idx；
    - **每个 LOD 各挑一个 elem 画整份新网格**，其余 elem 一律画 0（远近都看得见，
      旧部件不再渲染）；
    - `nodes`（节点名列表，按优先级降序）给定时优先挑列表里靠前节点的 elem ——
      用来避开带旋转/位移的节点（如 flare1 绕 X 转 45°、平移 1.45m）；
    - 顶点位置按 16 位归一化短整型存，编码范围受 pos_offset/pos_scale 限制，
      这里按新网格包围盒重算这俩值，越界的网格不再被「夹平」。
    """
    dm = DM.parse(res)
    names = dm["names"]
    prio = {n: i for i, n in enumerate(nodes)} if nodes else {}
    rank = {nid: prio[n] for nid, n in enumerate(names) if n in prio}

    # 新网格包围盒 → 重算量化 offset/scale（留 2% 余量，扁平网格给个下限防除零）
    if positions:
        lo = [min(p[i] for p in positions) for i in range(3)]
        hi = [max(p[i] for p in positions) for i in range(3)]
        pos_offset = [(lo[i] + hi[i]) / 2.0 for i in range(3)]
        pos_scale = [max((hi[i] - lo[i]) / 2.0, 1e-3) * 1.02 for i in range(3)]
    else:
        pos_offset, pos_scale = dm["pos_offset"], dm["pos_scale"]

    payload, parts = unpack_vertex_payload(res)
    offs = buffer_offsets(payload, parts["vertex"]["head_len"])
    o = offs[buffer_idx]
    channels = dm["buffers"][buffer_idx].channels
    vbytes, ibytes, vcount, tris = encode_mesh(positions, normals, uvs, indices,
                                               channels, pos_offset, pos_scale)
    table_at = struct.unpack_from("<I", payload, 16)[0]
    _vc, w1, w2, flags = struct.unpack_from("<4I", payload, table_at + buffer_idx * 32)
    new_flags = (flags & ~DM.FLAG_INDEX_PACKED) | (DM.FLAG_INDEX_32 if len(positions) > 65535 else 0)
    new_w2 = (w2 & 0xF0000000) | (len(ibytes) & 0x0FFFFFFF)
    newp = (payload[:o["v_at"]] + vbytes + ibytes + payload[o["i_at"] + o["i_len"]:])
    p = bytearray(newp)
    struct.pack_into("<I", p, table_at + buffer_idx * 32, vcount)
    struct.pack_into("<I", p, table_at + buffer_idx * 32 + 8, new_w2)
    struct.pack_into("<I", p, table_at + buffer_idx * 32 + 12, new_flags)

    # 把新 offset/scale 写回 lodsDump（0x28 / 0x38）
    lods = bytearray(parts["lods"])
    if len(lods) >= 0x44:
        struct.pack_into("<3f", lods, 0x28, *pos_offset)
        struct.pack_into("<3f", lods, 0x38, *pos_scale)
    parts = dict(parts)
    parts["lods"] = bytes(lods)
    out = join_regions(parts, new_vertex_block=pack_vertex_payload(bytes(p)))

    # 每个 LOD 挑一个 elem 画新网格，其余清零
    parts2, scenes2, items2 = _scan_elems(out)
    by_lod = {}
    for it in items2:
        by_lod.setdefault(it[0], []).append(it)
    for li, its in by_lod.items():
        # 按 nodes 优先级挑（rank 小者优先），挑不到就退回本 LOD 第一个 elem
        chosen = min(its, key=lambda it: (rank.get(it[1], 1 << 30), it[2]))
        for it in its:
            if it is chosen:
                struct.pack_into("<Q", scenes2, it[2] + 16, buffer_idx)
                struct.pack_into("<II", scenes2, it[2] + 36, 0, tris)
            else:
                struct.pack_into("<I", scenes2, it[2] + 40, 0)
    parts2 = dict(parts2)
    parts2["scenes"] = bytes(scenes2)
    return join_regions(parts2)


def replace_mesh(res, positions, normals, uvs, indices, buffer_idx=0, patch_elems=True):
    """用任意网格替换第 buffer_idx 个缓冲，并把引用它的 elem 改成新三角形数。"""
    payload, parts = unpack_vertex_payload(res)
    offs = buffer_offsets(payload, parts["vertex"]["head_len"])
    if buffer_idx >= len(offs):
        raise ValueError("buffer 序号越界")
    o = offs[buffer_idx]
    d0 = DM.parse(res)
    channels = d0["buffers"][buffer_idx].channels
    vbytes, ibytes, vcount, tris = encode_mesh(positions, normals, uvs, indices,
                                               channels, d0["pos_offset"], d0["pos_scale"])
    table_at = struct.unpack_from("<I", payload, 16)[0]
    _vc, w1, w2, flags = struct.unpack_from("<4I", payload, table_at + buffer_idx * 32)
    new_flags = (flags & ~DM.FLAG_INDEX_PACKED) | (DM.FLAG_INDEX_32 if len(positions) > 65535 else 0)
    new_w2 = (w2 & 0xF0000000) | (len(ibytes) & 0x0FFFFFFF)
    newp = (payload[:o["v_at"]] + vbytes + ibytes + payload[o["i_at"] + o["i_len"]:])
    p = bytearray(newp)
    struct.pack_into("<I", p, table_at + buffer_idx * 32, vcount)
    struct.pack_into("<I", p, table_at + buffer_idx * 32 + 8, new_w2)
    struct.pack_into("<I", p, table_at + buffer_idx * 32 + 12, new_flags)
    out = join_regions(parts, new_vertex_block=pack_vertex_payload(bytes(p)))
    if patch_elems:
        out = _patch_elem_triangles(out, buffer_idx, tris)
    return out