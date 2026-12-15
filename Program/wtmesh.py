# -*- coding: utf-8 -*-
"""把网格文件写进载具 .grp 的模型资源（整机替换）。

支持的输入格式（按扩展名）：
  * `.json` —— 本工具旧格式：`{vertices, normals, uvs, indices}`（`blender_wt_export.py` 导出；
               已是游戏局部空间，不旋转）。
  * `.obj`  —— Sculta / 任意 OBJ（默认按 Sculta 约定：Z-up 右手系，**+Y=车头/前、+X=右、+Z=上**；
               用 `| unwrap()` 生成的 UV 不在 OBJ 里，带贴图请改用 `.glb`）。
  * `.glb`  —— glTF 2.0 二进制（Sculta 默认导出：**Y-up**，含 NORMAL/TEXCOORD_0；`unwrap()` 后带 UV）。
  * `.stl`  —— 二进制 / ASCII STL（Z-up，三角面；无 UV，法线按 35° 折痕平滑重算）。

用法：
    python wtmesh.py 模型.grp 网格(.json|.obj|.glb|.stl) 输出.grp [模型资源名] [--node 节点名,...]
                    [--space sculta|as-is] [--scale 1.0] [--flip-v]

    --node     指定新网格挂到哪个节点（默认自动挑"矩阵中性"的节点，避开 flare1 这类
               带旋转/位移的部件，否则整机替换后模型会被那个矩阵搬走/转歪）。
    --space    坐标约定（默认 sculta）：sculta = 按 Sculta 约定转到游戏局部空间；
               as-is = 不旋转（网格已经是游戏局部空间：X 前 / Y 左 / Z 上）。
    --scale    统一缩放（默认 1.0；Sculta 默认单位=米，与游戏一致，一般不用改）。
    --flip-v   UV 上下翻转（贴图上下颠倒时用）。

坐标映射（与 `blender_wt_export.py` 的 CONVERT 一致，都是纯旋转 det=+1，不会镜像/翻法线）：
    游戏模型局部空间：X 前 / Y 左 / Z 上（实测 a5m4：fuse/wing/tail 节点都用它）
    Sculta 内部（obj/stl）Z-up：+Y 前、+X 右、+Z 上   → (x,y,z) → (y, -x, z)
    Sculta 导出的 glb（glTF Y-up = [x, z, -y]）      → (gx,gy,gz) → (-gz, -gx, gy)
    说明：Sculta-Pipe 里建车时请让**车头朝 +Y、上方朝 +Z、宽度沿 X**，桥接后就是游戏里的车头 +X。

历史：`load_mesh()` 原来只认 Blender 插件 JSON；2026-12-15 加 `.obj/.glb/.stl` 入口，
配合 AI 无头建模引擎 Sculta（`tools/sculta_setup.py` 按需下载，见 `docs/经验/AI无头建模-Sculta.md`）。
"""
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dynmodelwrite as DW
import dynmodel as DM
import grpwrite as GW

MODEL_CLASS = 0xB4B7D9C4
SKEL_CLASS = 0x56F81B6D

# 标准"模型局部空间"基：X 前 / Y 左 / Z 上（实测 a5m4 的 fuse/wing/tail 节点都用它）
_CANON_X = (1.0, 0.0, 0.0)
_CANON_Y = (0.0, 0.0, 1.0)
_CANON_Z = (0.0, 1.0, 0.0)

SMOOTH_ANGLE = 35.0     # 缺法线时按 35° 折痕角平滑（与 Sculta 默认导出一致）


def _close(a, b, eps=1e-3):
    return all(abs(a[i] - b[i]) < eps for i in range(3))


# ============================================================ 几何工具
def _norm(v):
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if l < 1e-12:
        return (0.0, 0.0, 1.0)
    return (v[0] / l, v[1] / l, v[2] / l)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _smooth_normals(positions, tris, angle_deg=SMOOTH_ANGLE):
    """按折痕角（默认 35°）算每角法线：同顶点相邻面夹角 ≤ angle 才参与平均（面积加权）。

    positions: [[x,y,z], ...]；tris: [(a,b,c), ...]（索引进 positions）。
    返回与 tris 同序的每角法线列表（len(tris)*3 个 (x,y,z)）。
    """
    cos_th = math.cos(math.radians(angle_deg))
    fn = []
    area = []
    for (a, b, c) in tris:
        pa, pb, pc = positions[a], positions[b], positions[c]
        e1 = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
        e2 = (pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2])
        cr = _cross(e1, e2)
        l = math.sqrt(cr[0] * cr[0] + cr[1] * cr[1] + cr[2] * cr[2])
        fn.append((cr[0] / l, cr[1] / l, cr[2] / l) if l > 1e-14 else (0.0, 0.0, 1.0))
        area.append(l * 0.5)
    # 顶点 → 相邻三角面
    adj = {}
    for ti, (a, b, c) in enumerate(tris):
        for v in (a, b, c):
            adj.setdefault(v, []).append(ti)
    out = []
    for ti, (a, b, c) in enumerate(tris):
        f = fn[ti]
        for v in (a, b, c):
            acc = [0.0, 0.0, 0.0]
            for tj in adj.get(v, ()):
                g = fn[tj]
                if g[0] * f[0] + g[1] * f[1] + g[2] * f[2] >= cos_th - 1e-9:
                    w = area[tj] if area[tj] > 1e-12 else 1e-9
                    acc[0] += g[0] * w
                    acc[1] += g[1] * w
                    acc[2] += g[2] * w
            n = _norm(acc)
            out.append(n)
    return out


def _space_xform(space, kind):
    """源坐标 → 游戏局部空间的旋转（3x3，行主序）。返回 None = 单位阵。"""
    if space == "as-is":
        return None
    if kind == "glb":
        # glTF Y-up → 游戏：(-gz, -gx, gy)（=Sculta 的 [x,z,-y] 逆变换后再转 Z-up→WT）
        return ((0.0, 0.0, -1.0), (-1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    # obj / stl：Sculta Z-up → 游戏：(y, -x, z)
    return ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))


def _apply_rot(v, m):
    if not m:
        return tuple(v)
    return (v[0] * m[0][0] + v[1] * m[0][1] + v[2] * m[0][2],
            v[0] * m[1][0] + v[1] * m[1][1] + v[2] * m[1][2],
            v[0] * m[2][0] + v[1] * m[2][1] + v[2] * m[2][2])


def _dedupe(corners):
    """corners: [(pos, normal, uv), ...] 按三角形顺序 → (vertices, normals, uvs, indices)。"""
    verts, normals, uvs, indices = [], [], [], []
    lookup = {}
    for (p, n, uv) in corners:
        key = (round(p[0], 6), round(p[1], 6), round(p[2], 6),
               round(n[0], 4), round(n[1], 4), round(n[2], 4),
               round(uv[0], 5), round(uv[1], 5))
        got = lookup.get(key)
        if got is None:
            got = len(verts)
            lookup[key] = got
            verts.append([p[0], p[1], p[2]])
            normals.append([n[0], n[1], n[2]])
            uvs.append([uv[0], uv[1]])
        indices.append(got)
    return verts, normals, uvs, indices


# ============================================================ OBJ
def _parse_obj(text, space, flip_v):
    positions, uvs, normals = [], [], []
    faces = []          # 每角 (vi, ti|None, ni|None)
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        tag = parts[0]
        if tag == "v" and len(parts) >= 4:
            positions.append([float(parts[1]), float(parts[2]), float(parts[3])])
        elif tag == "vt" and len(parts) >= 3:
            uvs.append((float(parts[1]), float(parts[2])))
        elif tag == "vn" and len(parts) >= 4:
            normals.append(_norm((float(parts[1]), float(parts[2]), float(parts[3]))))
        elif tag == "f" and len(parts) >= 4:
            poly = []
            for tok in parts[1:]:
                sp = tok.split("/")
                vi = int(sp[0])
                vi = vi - 1 if vi > 0 else len(positions) + vi
                ti = ni = None
                if len(sp) > 1 and sp[1]:
                    ti = int(sp[1])
                    ti = ti - 1 if ti > 0 else len(uvs) + ti
                if len(sp) > 2 and sp[2]:
                    ni = int(sp[2])
                    ni = ni - 1 if ni > 0 else len(normals) + ni
                poly.append((vi, ti, ni))
            for k in range(1, len(poly) - 1):
                faces.append((poly[0], poly[k], poly[k + 1]))
    if not positions or not faces:
        raise ValueError("OBJ 里没有网格（v/f 为空）")
    rot = _space_xform(space, "obj")
    pos = [_apply_rot(p, rot) for p in positions]
    tris = [(a[0], b[0], c[0]) for (a, b, c) in faces]
    # 法线：obj 里全带 vn 才用 vn，否则按 35° 折痕平滑重算
    has_vn = all(c[2] is not None for f in faces for c in f)
    if has_vn:
        cn = [_apply_rot(normals[c[2]], rot) for f in faces for c in f]
    else:
        cn = [_apply_rot(n, rot) for n in _smooth_normals(pos, tris)]
    cuvs = []
    for f in faces:
        for c in f:
            uv = uvs[c[1]] if c[1] is not None else (0.0, 0.0)
            cuvs.append((uv[0], 1.0 - uv[1] if flip_v else uv[1]))
    corners = []
    for ci, tri in enumerate(tris):
        for k, vi in enumerate(tri):
            corners.append((pos[vi], cn[ci * 3 + k], cuvs[ci * 3 + k]))
    return _dedupe(corners)


# ============================================================ STL
def _parse_stl(data, space, flip_v):
    tris_raw = []
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if len(data) >= 84 + n * 50:
            off = 84
            for _ in range(n):
                vals = struct.unpack_from("<12fH", data, off)
                off += 50
                tris_raw.append(((vals[3], vals[4], vals[5]),
                                 (vals[6], vals[7], vals[8]),
                                 (vals[9], vals[10], vals[11])))
    if not tris_raw:
        # ASCII STL
        cur = []
        for raw in data.decode("utf-8", "replace").splitlines():
            sp = raw.strip().split()
            if len(sp) >= 4 and sp[0] == "vertex":
                cur.append((float(sp[1]), float(sp[2]), float(sp[3])))
                if len(cur) == 3:
                    tris_raw.append(tuple(cur))
                    cur = []
    if not tris_raw:
        raise ValueError("STL 里没有三角面")
    rot = _space_xform(space, "stl")
    # 焊接同位置顶点后按 35° 折痕平滑
    positions, tris, weld = [], [], {}
    for tri in tris_raw:
        ids = []
        for p in tri:
            q = _apply_rot(p, rot)
            key = (round(q[0], 6), round(q[1], 6), round(q[2], 6))
            vi = weld.get(key)
            if vi is None:
                vi = len(positions)
                weld[key] = vi
                positions.append(list(q))
            ids.append(vi)
        tris.append(tuple(ids))
    ns = _smooth_normals(positions, tris)
    corners = []
    for ci, tri in enumerate(tris):
        for k, vi in enumerate(tri):
            corners.append((positions[vi], ns[ci * 3 + k], (0.0, 0.0)))
    return _dedupe(corners)


# ============================================================ GLB (glTF 2.0 binary)
_GLB_COMP = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
_GLB_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


def _read_accessor(gltf, binaries, idx, want_vec=None):
    """读一个 accessor → 扁平 float/int 列表（每元素 want_vec 个分量，默认按 type）。"""
    acc = gltf["accessors"][idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    comp = acc["componentType"]
    fmt, size = _GLB_COMP[comp]
    ncomp = _GLB_NCOMP[acc["type"]]
    count = acc["count"]
    base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride") or (size * ncomp)
    buf = binaries[bv.get("buffer", 0)]
    out = []
    for i in range(count):
        off = base + i * stride
        vals = struct.unpack_from("<" + fmt * ncomp, buf, off)
        if acc.get("normalized"):
            mx = {"B": 255.0, "H": 65535.0, "b": 127.0, "h": 32767.0}.get(fmt)
            if mx:
                vals = tuple(max(-1.0, v / mx) if fmt in "bh" else v / mx for v in vals)
        out.extend(vals)
    return out, ncomp, count


def _mat4_mul(a, b):
    """列主序 4x4 相乘（a*b）。"""
    r = [0.0] * 16
    for c in range(4):
        for rr in range(4):
            r[c * 4 + rr] = sum(a[k * 4 + rr] * b[c * 4 + k] for k in range(4))
    return r


def _trs_matrix(node):
    if "matrix" in node:
        return [float(x) for x in node["matrix"]]
    t = node.get("translation") or [0.0, 0.0, 0.0]
    q = node.get("rotation") or [0.0, 0.0, 0.0, 1.0]
    s = node.get("scale") or [1.0, 1.0, 1.0]
    x, y, z, w = [float(v) for v in q]
    # 四元数 → 3x3
    r00 = 1 - 2 * (y * y + z * z); r01 = 2 * (x * y - z * w); r02 = 2 * (x * z + y * w)
    r10 = 2 * (x * y + z * w); r11 = 1 - 2 * (x * x + z * z); r12 = 2 * (y * z - x * w)
    r20 = 2 * (x * z - y * w); r21 = 2 * (y * z + x * w); r22 = 1 - 2 * (x * x + y * y)
    sx, sy, sz = [float(v) for v in s]
    return [r00 * sx, r10 * sx, r20 * sx, 0.0,
            r01 * sy, r11 * sy, r21 * sy, 0.0,
            r02 * sz, r12 * sz, r22 * sz, 0.0,
            float(t[0]), float(t[1]), float(t[2]), 1.0]


def _mat4_point(m, p):
    x, y, z = p
    return (m[0] * x + m[4] * y + m[8] * z + m[12],
            m[1] * x + m[5] * y + m[9] * z + m[13],
            m[2] * x + m[6] * y + m[10] * z + m[14])


def _mat4_normal(m, n):
    """法线用逆转置（这里直接算 3x3 伴随矩阵；纯旋转/等比缩放时等价）。"""
    a = [[m[0], m[4], m[8]], [m[1], m[5], m[9]], [m[2], m[6], m[10]]]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
           - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if abs(det) < 1e-14:
        return tuple(n)
    inv = [[(a[1][1] * a[2][2] - a[1][2] * a[2][1]) / det,
            (a[0][2] * a[2][1] - a[0][1] * a[2][2]) / det,
            (a[0][1] * a[1][2] - a[0][2] * a[1][1]) / det],
           [(a[1][2] * a[2][0] - a[1][0] * a[2][2]) / det,
            (a[0][0] * a[2][2] - a[0][2] * a[2][0]) / det,
            (a[0][2] * a[1][0] - a[0][0] * a[1][2]) / det],
           [(a[1][0] * a[2][1] - a[1][1] * a[2][0]) / det,
            (a[0][1] * a[2][0] - a[0][0] * a[2][1]) / det,
            (a[0][0] * a[1][1] - a[0][1] * a[1][0]) / det]]
    # 逆转置 = inv^T：向量的第 i 分量 = Σ_j n_j * inv[i][j]? 用 inv^T 乘 → (inv^T·n)_i = Σ_j inv[j][i]*n_j
    return _norm((inv[0][0] * n[0] + inv[1][0] * n[1] + inv[2][0] * n[2],
                  inv[0][1] * n[0] + inv[1][1] * n[1] + inv[2][1] * n[2],
                  inv[0][2] * n[0] + inv[1][2] * n[1] + inv[2][2] * n[2]))


def _parse_glb(data, space, flip_v, scale):
    if data[:4] != b"glTF":
        raise ValueError("不是 GLB（magic 不是 glTF）")
    ver, length = struct.unpack_from("<II", data, 4)
    if ver != 2:
        raise ValueError("只支持 glTF 2.0 二进制（当前 %r）" % (ver,))
    off = 12
    gltf = None
    binaries = []
    while off + 8 <= len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        chunk = data[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:      # JSON
            gltf = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:    # BIN
            binaries.append(chunk)
    if gltf is None:
        raise ValueError("GLB 缺 JSON chunk")
    # 节点世界矩阵（scene → DFS；无 nodes 时直接遍历 meshes）
    instances = []
    nodes = gltf.get("nodes") or []
    if nodes:
        scenes = gltf.get("scenes") or [{}]
        si = gltf.get("scene", 0)
        scene = scenes[si] if si < len(scenes) else scenes[0]
        roots = scene.get("nodes") or [i for i in range(len(nodes))]

        def walk(ni, parent):
            nd = nodes[ni]
            m = _mat4_mul(parent, _trs_matrix(nd))
            if "mesh" in nd:
                if "EXT_mesh_gpu_instancing" in (nd.get("extensions") or {}):
                    sys.stderr.write("警告: 忽略 EXT_mesh_gpu_instancing（只取首个实例的几何）\n")
                instances.append((nd["mesh"], m))
            for c in nd.get("children") or []:
                walk(c, m)

        ident = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
        for r in roots:
            walk(r, ident)
    else:
        instances = [(i, None) for i in range(len(gltf.get("meshes") or []))]
    rot = _space_xform(space, "glb")
    corners = []
    any_geo = False
    for (mi, mat) in instances:
        mesh = gltf["meshes"][mi]
        for prim in mesh.get("primitives") or []:
            if prim.get("mode", 4) != 4:
                sys.stderr.write("警告: 跳过非三角形 primitive（mode=%r）\n" % (prim.get("mode"),))
                continue
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            pos_flat, _, nv = _read_accessor(gltf, binaries, attrs["POSITION"])
            pos = [(pos_flat[i * 3], pos_flat[i * 3 + 1], pos_flat[i * 3 + 2]) for i in range(nv)]
            nor = None
            if "NORMAL" in attrs:
                nf, _, nn = _read_accessor(gltf, binaries, attrs["NORMAL"])
                if nn == nv:
                    nor = [(nf[i * 3], nf[i * 3 + 1], nf[i * 3 + 2]) for i in range(nv)]
            uv = None
            if "TEXCOORD_0" in attrs:
                uf, _, un = _read_accessor(gltf, binaries, attrs["TEXCOORD_0"])
                if un == nv:
                    uv = [(uf[i * 2], uf[i * 2 + 1]) for i in range(nv)]
            if "indices" in prim:
                idxs, _, _ = _read_accessor(gltf, binaries, prim["indices"])
                idxs = [int(x) for x in idxs]
            else:
                idxs = list(range(nv))
            tris = [(idxs[i], idxs[i + 1], idxs[i + 2]) for i in range(0, len(idxs) - 2, 3)]
            if not tris:
                continue
            any_geo = True
            # 节点变换 + 坐标轴旋转 + 缩放
            p2 = []
            for p in pos:
                q = _mat4_point(mat, p) if mat else p
                q = _apply_rot(q, rot)
                p2.append((q[0] * scale, q[1] * scale, q[2] * scale))
            if nor is not None:
                n2 = []
                for n in nor:
                    q = _mat4_normal(mat, n) if mat else n
                    n2.append(_norm(_apply_rot(q, rot)))
                cnorm = [n2[vi] for tri in tris for vi in tri]
            else:
                cnorm = _smooth_normals(p2, tris)
            cuvs = []
            for tri in tris:
                for vi in tri:
                    if uv is not None:
                        u, v = uv[vi]
                    else:
                        u, v = 0.0, 0.0
                    cuvs.append((u, 1.0 - v if flip_v else v))
            ci = 0
            for tri in tris:
                for vi in tri:
                    corners.append((p2[vi], cnorm[ci], cuvs[ci]))
                    ci += 1
    if not any_geo:
        raise ValueError("GLB 里没有三角形网格（meshes 为空或没有 POSITION）")
    return _dedupe(corners)


# ============================================================ 入口
def _scale_uvs_flip(mesh, flip_v):
    verts, normals, uvs, indices = mesh
    if flip_v:
        uvs = [[u, 1.0 - v] for (u, v) in uvs]
    return [list(p) for p in verts], [list(n) for n in normals], [list(u) for u in uvs], list(indices)


def _load_obj_mesh(path, space, scale, flip_v):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    verts, normals, uvs, indices = _parse_obj(text, space, flip_v)
    if scale != 1.0:
        verts = [[p[0] * scale, p[1] * scale, p[2] * scale] for p in verts]
    return verts, normals, uvs, indices


def _load_glb_mesh(path, space, scale, flip_v):
    with open(path, "rb") as f:
        data = f.read()
    return _parse_glb(data, space, flip_v, scale)


def _load_stl_mesh(path, space, scale, flip_v):
    with open(path, "rb") as f:
        data = f.read()
    verts, normals, uvs, indices = _parse_stl(data, space, flip_v)
    if scale != 1.0:
        verts = [[p[0] * scale, p[1] * scale, p[2] * scale] for p in verts]
    return verts, normals, uvs, indices


def _load_json_mesh(path, scale, flip_v):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    verts = d["vertices"]; normals = d["normals"]; uvs = d["uvs"]; indices = d["indices"]
    return _scale_uvs_flip((verts, normals, uvs, indices), flip_v)


def load_mesh(path, space=None, scale=1.0, flip_v=False):
    """读网格文件 → (vertices, normals, uvs, indices)（游戏局部空间）。

    space 默认按扩展名：.json = 游戏空间（不旋转）；.obj/.stl = sculta（Z-up）；.glb = sculta（Y-up）。
    """
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        return _load_json_mesh(path, scale, flip_v)
    sp = space or "sculta"
    if sp not in ("sculta", "as-is"):
        raise ValueError("--space 只支持 sculta | as-is（当前 %r）" % (sp,))
    if ext == ".obj":
        return _load_obj_mesh(path, sp, scale, flip_v)
    if ext == ".glb":
        return _load_glb_mesh(path, sp, scale, flip_v)
    if ext == ".stl":
        return _load_stl_mesh(path, sp, scale, flip_v)
    raise ValueError("不支持的网格格式: %s（支持 .json/.obj/.glb/.stl）" % ext)


def _find_skeleton(info, model_name):
    """按名字找和模型配套的骨架；找不到就退回任意一个骨架。"""
    for e in info["entries"]:
        if e["classId"] == SKEL_CLASS and e["name"] == model_name + "_skeleton":
            return e["data"]
    for e in info["entries"]:
        if e["classId"] == SKEL_CLASS:
            return e["data"]
    return None


def _canonical_nodes(info, model_name):
    """返回矩阵近似"中性"（零平移 + 纯 Y/Z 交换基）的节点名，fuse 优先。

    这些节点的局部空间和模型顶点空间一致，新网格挂上去不会被搬走/转歪。
    """
    skel = _find_skeleton(info, model_name)
    if skel is None:
        return []
    try:
        sk = DM.parse_skeleton(skel)
    except Exception:
        return []

    def is_canon(tm):
        if len(tm) < 16:
            return False
        cx = tm[0:3]
        cy = tm[4:7]
        cz = tm[8:11]
        t = tm[12:15]
        return (_close(cx, _CANON_X) and _close(cy, _CANON_Y)
                and _close(cz, _CANON_Z) and _close(t, (0.0, 0.0, 0.0)))
    canon = [n for n, tm in sk.items() if is_canon(tm)]
    canon.sort(key=lambda n: (n != "fuse", n))
    return canon


def apply_mesh_to_grp(grp_path, mesh, out_path, only_resource=None, nodes=None):
    """把网格写进 .grp 里的模型资源；only_resource 给定时只改那个资源。"""
    info = GW.read_entries(grp_path)
    verts, normals, uvs, indices = mesh
    done = []
    for e in info["entries"]:
        if e["classId"] != MODEL_CLASS:
            continue
        if only_resource and e["name"] != only_resource:
            continue
        try:
            node_list = nodes
            if node_list is None:
                node_list = _canonical_nodes(info, e["name"])
            e["data"] = DW.replace_model_all(e["data"], verts, normals, uvs, indices,
                                             0, nodes=node_list)
            tag = ("@" + node_list[0]) if node_list else "@LOD0首elem(未找到中性节点)"
            done.append(e["name"] + tag)
        except Exception as ex:
            done.append("%s(失败:%s)" % (e["name"], ex))
    GW.write_grp(out_path, info["entries"], info["resData"], info["resDataNum"])
    return done


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("用法: python wtmesh.py 模型.grp 网格(.json|.obj|.glb|.stl) 输出.grp [模型资源名] [--node 节点名,...]")
        sys.exit(1)
    grp, mesh_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
    only = None
    nodes = None
    space = None
    scale = 1.0
    flip_v = False
    i = 4
    while i < len(sys.argv):
        a = sys.argv[i]
        if a == "--res" and i + 1 < len(sys.argv):
            only = sys.argv[i + 1]
            i += 2
        elif a == "--node" and i + 1 < len(sys.argv):
            nodes = sys.argv[i + 1].split(",")
            i += 2
        elif a == "--space" and i + 1 < len(sys.argv):
            space = sys.argv[i + 1]
            i += 2
        elif a == "--scale" and i + 1 < len(sys.argv):
            scale = float(sys.argv[i + 1])
            i += 2
        elif a == "--flip-v":
            flip_v = True
            i += 1
        elif only is None and not a.startswith("--"):
            only = a  # 兼容旧用法：第 4 个位置参数 = 资源名
            i += 1
        else:
            i += 1
    mesh = load_mesh(mesh_path, space=space, scale=scale, flip_v=flip_v)
    print("网格: %s → %d 顶点 / %d 三角形（%s）"
          % (mesh_path, len(mesh[0]), len(mesh[3]) // 3,
             ("space=" + space) if space else os.path.splitext(mesh_path)[1].lower() + " 默认映射"))
    if nodes:
        print("指定节点:", nodes)
    done = apply_mesh_to_grp(grp, mesh, out, only, nodes)
    print("已写模型资源:", done)
