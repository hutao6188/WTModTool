# -*- coding: utf-8 -*-
"""dynModel 资源最小写回：重命名节点（RoNameMapEx 重建）。

用途：模型里的挂点/螺旋桨/起落架节点名必须与武器预设的 `Weapon.emitter` 一致。
Blender 出的模型节点名不对时，用这个把节点名改成游戏要的名字。

只重建「节点名表」这一段，其余字节原样保留：
  [0x14 … vertex block][lodsDump][u32 nameDumpSize][nameDump][scenes…]
"""
import struct
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dynmodel as DM


def _name_dump_region(res):
    """定位节点名表：返回 (size_at, dump_at, dump_len, end)。"""
    lods_size = struct.unpack_from("<I", res, 0)[0]
    _bufs, pos = DM.read_vertex_data(res, 0x14, struct.unpack_from("<I", res, 0x10)[0])
    pos += lods_size            # 跳过 lodsDump
    if pos + 4 > len(res):
        raise ValueError("节点名表起点越界")
    dsize = struct.unpack_from("<I", res, pos)[0]
    return pos, pos + 4, dsize, pos + 4 + dsize


def rename_nodes(res, mapping):
    """把模型资源里的节点按 mapping{旧名:新名} 重命名，返回新字节。

    重建 dump：保留 names_at/count/ids_at/id_count 布局，重排字符串池。
    """
    size_at, dump_at, dsize, end = _name_dump_region(res)
    dump = res[dump_at:dump_at + dsize]
    if len(dump) < 0x20:
        raise ValueError("节点名 dump 太短")
    names_at, count = struct.unpack_from("<2I", dump, 0)
    ids_at, id_count = struct.unpack_from("<2I", dump, 16)
    if id_count != count:
        raise ValueError("名字数 != id 数")
    # 读出旧名与 id
    names = [""] * count
    ids = []
    for i in range(count):
        ptr = struct.unpack_from("<Q", dump, names_at + i * 8)[0]
        e = dump.find(b"\0", ptr)
        if e < 0:
            e = len(dump)
        names[i] = dump[ptr:e].decode("latin-1")
        ids.append(struct.unpack_from("<H", dump, ids_at + i * 2)[0])
    # 新名
    new_names = [mapping.get(n, n) for n in names]
    if new_names == names:
        return res                      # 无需改动
    # 重建 dump：头部 0x20 + 偏移表(count*8) + id表(count*2) + 字符串池（8 字节对齐）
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
    new_dump = bytearray(total)
    struct.pack_into("<2I", new_dump, 0, off_tbl_at, count)
    struct.pack_into("<2I", new_dump, 16, id_tbl_at, count)
    for i in range(count):
        struct.pack_into("<Q", new_dump, off_tbl_at + i * 8, ptrs[i])
        struct.pack_into("<H", new_dump, id_tbl_at + i * 2, ids[i])
    new_dump[pool_at:pool_at + len(pool)] = pool
    out = bytearray()
    out += res[:size_at]
    out += struct.pack("<I", len(new_dump))
    out += bytes(new_dump)
    out += res[end:]
    return bytes(out)


if __name__ == "__main__":
    import sys
    import grp as G
    path = sys.argv[1] if len(sys.argv) > 1 else \
        r"F:\WarThunderOffline\client\content\base\res\aircrafts\a5m.grp"
    g = G.TankGrp(path)
    for name in g.models()[:3]:
        res = g.resource(name)
        dm = DM.parse(res)
        before = dm["names"]
        print("==", name, "节点数", len(before))
        print("   前 12 个:", before[:12])
        if before:
            m = {before[0]: before[0] + "_x"}
            new = rename_nodes(res, m)
            dm2 = DM.parse(new)
            print("   改名后:", dm2["names"][:3],
                  "| 顶点缓冲数不变:", len(dm2["buffers"]) == len(dm["buffers"]),
                  "| LOD 数不变:", len(dm2["lods"]) == len(dm["lods"]))
