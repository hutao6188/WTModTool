# -*- coding: utf-8 -*-
"""
collision_decode.py — War Thunder `<model>_collision` (decompressed .dec.bin) decoder.

Reverse-engineered from aces.exe (CollisionResource::load, v3 format) + DagorEngine
collisionGameRes.cpp reference. Decodes the per-node metadata, names, quantized
vertices, triangle counts, AND the triangle index (connectivity) bitstream.

Index bitstream = recursive tag tree (aces.exe 0x145264B50, RVA 0x5264B50):
  read u8 tag; 1..252 -> recurse tag children (pre-order); 0/255 -> 16B leaf;
  253/254 -> 8B leaf. Each leaf decodes 1..4 triangles (two triangle strips).
  The node-table +4 field is the uint16 INDEX COUNT (= 3 * triangles), NOT bytes.

File layout (decompressed inner content, after the 0xACE5xxxx label + Oodle/Zstd block):
  0x00     108 B  header: bsphere{xyz,r2} x2, BBox3, radius, flags, 12 section counts
  0x6C     198x8  physMat table {f32 scale, u32 physMatId}
  0x69C    198x48 node table:
                     +0  u32  namePoolOff+1
                     +4  u32  indexCount (uint16 index count = 3 * triangles)
                     +8  u16  node type (3/7)
                     +0xa u16  (0)
                     +0xc u16  physMat index (0xFFFF = invalid)
                     +0xe u16  (0)
                     +0x10 u16 (0)
                     +0x12 u8   (flags&0x1f)
                     +0x13 u8   (0)
                     +0x14 24B  modelBBox (min,max as 6 f32)
                     +0x2c f32  cachedMaxTmScale
  0x2BBC    198x48 TMatrix (plain 48-byte matrices)
  0x50DC    per-node geometry:
                     +0   36B  quant header {1/step(3 f32), step(3 f32), bboxMin(3 f32)}
                     +36  44B  vertex tab {magic 0x694C4264, u16 ver, u8 8, u8 0x1c,
                                  u32 count, u32 count2, bbox(6 f32), u32 extra(v2)}
                     +80  count2*8 B  vertices (count2 verts, 4x u16: x,y,z,aux)
                     +... bit-packed index codec (0x5264B50) -> 'count' u32 values
  0x39E46    3439 B  name pool (198 NUL-terminated names)
"""
import struct

def _u32(d, o): return struct.unpack_from('<I', d, o)[0]
def _u16(d, o): return struct.unpack_from('<H', d, o)[0]
def _f32(d, o): return struct.unpack_from('<f', d, o)[0]

MAGIC = 0x694C4264

def _se(x, bits):
    x &= (1 << bits) - 1
    if x & (1 << (bits - 1)):
        x -= (1 << bits)
    return x


def decode_index_stream(d, bs, count):
    """Decode the recursive tag tree at byte offset `bs` (budget `count`).

    Returns the flat list of uint16 triangle indices (3 per triangle).
    """
    pos = [bs]
    budget = [0]
    out = []

    def rd(n):
        v = d[pos[0]:pos[0] + n]
        pos[0] += n
        return v

    def tree():
        tag = rd(1)[0]
        al = (tag + 3) & 0xFF
        if al > 3:                                  # internal node: tag 1..252
            budget[0] += 16
            for _ in range(tag):
                tree()
            return
        budget[0] += 28
        if al > 1:                                  # 16-byte leaf: tag 0 / 255
            v0, v1, v2, v3 = struct.unpack_from('<4I', rd(16), 0)
        else:                                       # 8-byte leaf: tag 253 / 254
            v0, v1 = struct.unpack_from('<2I', rd(8), 0)
            v2 = 0x20000000 if tag == 253 else 0
            v3 = 0
        if tag == 255:                              # empty leaf
            return
        base = v1 & 0xFFFFFF
        A = _se(v0 & 0x1FFF, 13)
        B = _se((v0 >> 13) & 0x1FFF, 13)
        C = _se(((v1 >> 24) << 5) | ((v0 >> 26) & 0x1F), 13)
        G = v2 & 0xFFFF
        D = _se((v2 >> 16) & 0x1FFF, 13)
        E = _se(v3 & 0x1FFF, 13)
        F = _se((v3 >> 13) & 0x1FFF, 13)
        sw1 = (v2 >> 29) & 1
        sw2 = (v2 >> 30) & 1
        out.append((base, base + A, base + B))
        if C != B:
            a = A if not sw1 else B
            b = B if not sw1 else A
            out.append((base + a, base + b, base + C))
        if D != E:
            out.append((base + G, base + G + D, base + G + E))
            if F != E:
                dd = D if not sw2 else E
                ee = E if not sw2 else D
                out.append((base + G + dd, base + G + ee, base + G + F))

    while budget[0] < count:
        tree()
    return [x for t in out for x in t]


class CollisionNode:
    __slots__ = ('idx', 'name', 'name_off', 'tri_count', 'vert_count', 'index_bytes',
                 'node_type', 'physmat', 'bbmin', 'bbmax', 'tm_scale',
                 'scale', 'step', 'qbbmin', 'count', 'count2', 'vertices',
                 'indices', 'tab_bbox', 'tm')

    def __repr__(self):
        bb = self.bbmin + self.bbmax
        return (f"<node {self.idx} '{self.name}' tris={self.tri_count} "
                f"verts={self.vert_count} bbox=({bb[0]:.3f},{bb[1]:.3f},{bb[2]:.3f})-"
                f"({bb[3]:.3f},{bb[4]:.3f},{bb[5]:.3f})>")


def parse_data(d):
    """解一个解压后的 collision 资源（bytes）。返回 (d, nodes, flags, sec_counts)。"""
    # ---- header ----
    flags = _u32(d, 0x3C)
    # 12 section counts at 0x40..0x6B
    sec_counts = [_u32(d, 0x40 + i*4) for i in range(11)]
    num_nodes = sec_counts[0]
    name_pool_size = sec_counts[9]   # section 9

    # ---- name pool (EOF) ----
    pool_start = len(d) - name_pool_size
    pool = d[pool_start:]
    # name -> offset map
    name_offsets = {}
    cur = 0
    for nm in pool.split(b'\x00'):
        if nm:
            name_offsets[nm.decode('ascii', 'replace')] = cur
        cur += len(nm) + 1
    off_to_name = {o: n for n, o in name_offsets.items()}

    # ---- node table ----
    # header is 0x6C bytes, then physMat table = num_nodes x 8B, then the node table.
    NODE = 0x6C + num_nodes * 8
    nodes = []
    for i in range(num_nodes):
        o = NODE + i*48
        name_off = _u32(d, o) - 1
        n = CollisionNode()
        n.idx = i
        n.name_off = name_off
        n.name = off_to_name.get(name_off, f"<off {name_off}>")
        n.index_bytes = _u32(d, o+4)          # uint16 index count
        n.tri_count = n.index_bytes // 3
        n.node_type = _u16(d, o+8)
        n.physmat = _u16(d, o+0xc)
        n.bbmin = (_f32(d, o+0x14), _f32(d, o+0x18), _f32(d, o+0x1c))
        n.bbmax = (_f32(d, o+0x20), _f32(d, o+0x24), _f32(d, o+0x28))
        n.tm_scale = _f32(d, o+0x2c)
        nodes.append(n)

    # ---- TMatrix table (per-node 3x3 rotation row-major + translation) ----
    # 12 f32 each: m0..m8 = rotation rows r0,r1,r2; m9..m11 = translation.
    TM = NODE + num_nodes * 48
    for i, n in enumerate(nodes):
        n.tm = struct.unpack_from('<12f', d, TM + i * 48)

    # ---- locate vertex tabs (magic) in section-4 region ----
    SEC4 = NODE + num_nodes * 96
    SEC4_END = pool_start
    tabs = []
    off = SEC4
    while off < SEC4_END - 4:
        if _u32(d, off) == MAGIC:
            tabs.append(off)
            off += 4
        else:
            off += 4
    # better: linear scan (magic can be unaligned)
    tabs = []
    for off in range(SEC4, SEC4_END - 4):
        if _u32(d, off) == MAGIC:
            tabs.append(off)

    # 飞机的 collision 里大量节点没有几何（indicesCount=0，如纯逻辑部件/装饰节点），
    # 只有带三角形的节点才有 MAGIC 顶点表 → 按"有几何的节点"顺序配对，而不是 node 总数。
    geo_nodes = [n for n in nodes if n.index_bytes > 0]
    assert len(tabs) == len(geo_nodes), (
        f"magic count {len(tabs)} != 有几何的节点数 {len(geo_nodes)}（总数 {num_nodes}）")

    # ---- per-node geometry ----
    for n, t in zip(geo_nodes, tabs):
        hdr = t - 36
        n.scale = (_f32(d, hdr), _f32(d, hdr+4), _f32(d, hdr+8))
        n.step = (_f32(d, hdr+12), _f32(d, hdr+16), _f32(d, hdr+20))
        n.qbbmin = (_f32(d, hdr+24), _f32(d, hdr+28), _f32(d, hdr+32))
        n.count = _u32(d, t+8)
        n.count2 = _u32(d, t+0xc)
        n.vert_count = n.count2
        n.tab_bbox = (
            (_f32(d, t+0x10), _f32(d, t+0x14), _f32(d, t+0x18)),
            (_f32(d, t+0x1c), _f32(d, t+0x20), _f32(d, t+0x24)),
        )
        # vertices: count2 verts, 8 bytes each = 3x 21-bit packed ints (x,y,z)
        # decode: vertex = int21 * (bbox_width / 2^21) + bbox_min
        w = (n.bbmax[0]-n.bbmin[0], n.bbmax[1]-n.bbmin[1], n.bbmax[2]-n.bbmin[2])
        step21 = (w[0]/(1<<21), w[1]/(1<<21), w[2]/(1<<21))
        vbase = t + 44
        verts = []
        for v in range(n.count2):
            o = vbase + v*8
            V = int.from_bytes(d[o:o+8], 'little')
            x = (V & 0x1FFFFF)          * step21[0] + n.bbmin[0]
            y = ((V >> 21) & 0x1FFFFF)  * step21[1] + n.bbmin[1]
            z = ((V >> 42) & 0x1FFFFF)  * step21[2] + n.bbmin[2]
            verts.append((x, y, z, 0))
        n.vertices = verts
        # triangle indices (connectivity)
        bs = t + 44 + n.count2 * 8
        n.indices = decode_index_stream(d, bs, n.count)

    return d, nodes, flags, sec_counts


def parse(path):
    """从文件路径解一个 collision 资源（兼容旧接口）。"""
    return parse_data(open(path, 'rb').read())


def apply_node_tm(n, p):
    """把节点局部点 p=(x,y,z) 经该节点的 TMatrix 转到世界坐标。

    TMatrix 12 f32 布局是**列主序**（本轮用整车 bbox 对齐 header BBox3 钉死：
    列主序让 198 个节点的世界 bbox 与文件头 vFullBBox 完全重合、0 个越界节点；
    行主序会有 1 个节点（ex_decor_r_07）z 越界到 2.82，且炮管够不到炮口 6.589）：

        m0  m3  m6   第 0 列（x 基）
        m1  m4  m7   第 1 列（y 基）
        m2  m5  m8   第 2 列（z 基）
        m9  m10 m11  平移

    世界坐标 = R · local + t，R 的列依次是 (m0,m1,m2)、(m3,m4,m5)、(m6,m7,m8)。
    """
    m = n.tm
    x, y, z = p[0], p[1], p[2]
    return (m[0] * x + m[3] * y + m[6] * z + m[9],
            m[1] * x + m[4] * y + m[7] * z + m[10],
            m[2] * x + m[5] * y + m[8] * z + m[11])


def world_vertices(n):
    """节点局部顶点 → 世界坐标（逐点 apply_node_tm）。"""
    return [apply_node_tm(n, v) for v in n.vertices]


def world_bbox(n):
    vs = world_vertices(n)
    xs = [v[0] for v in vs]
    ys = [v[1] for v in vs]
    zs = [v[2] for v in vs]
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


if __name__ == '__main__':
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else \
        r"E:\DSH\_wt\tiger_grp\pzkpfw_VI_ausf_B_tiger_h_collision.dec.bin"
    d, nodes, flags, sec = parse(path)
    print(f"flags={flags:#x} nodes={len(nodes)}")
    print(f"total triangles = {sum(n.tri_count for n in nodes)}")
    print(f"total vertices  = {sum(n.vert_count for n in nodes)}")

    targets = ['body_front_dm', 'superstructure_front_dm', 'turret_02_front_dm', 'gun_mask_dm']
    print("\n=== target boards ===")
    for name in targets:
        m = [n for n in nodes if n.name == name]
        if not m:
            print(f"{name}: NOT FOUND")
            continue
        n = m[0]
        bbmin, bbmax = world_bbox(n)
        print(f"\n{name}  (node {n.idx}, type={n.node_type}, physmat={n.physmat:#x})")
        print(f"  triangles = {n.tri_count}   vertices = {n.vert_count}")
        print(f"  modelBBox = ({n.bbmin[0]:.4f},{n.bbmin[1]:.4f},{n.bbmin[2]:.4f}) - "
              f"({n.bbmax[0]:.4f},{n.bbmax[1]:.4f},{n.bbmax[2]:.4f})")
        print(f"  world bbox = ({bbmin[0]:.4f},{bbmin[1]:.4f},{bbmin[2]:.4f}) - "
              f"({bbmax[0]:.4f},{bbmax[1]:.4f},{bbmax[2]:.4f})")
        print(f"  quant scale = {n.scale}  step = {n.step}  bboxMin = {n.qbbmin}")
        print(f"  first 3 verts:")
        for v in n.vertices[:3]:
            print(f"    ({v[0]:.4f}, {v[1]:.4f}, {v[2]:.4f})  aux={v[3]:#06x}")
        print(f"  indices = {len(n.indices)} (first 18: {n.indices[:18]})")
