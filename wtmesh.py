# -*- coding: utf-8 -*-
"""把 Blender 导出的网格 JSON 写进载具 .grp。

配套：blender_wt_export.py（Blender 侧导出 JSON）。

用法：
    python wtmesh.py 模型.grp 网格.json 输出.grp [模型资源名] [--node 节点名[,节点名...]]

    --node  指定新网格挂到哪个节点（默认自动挑"矩阵中性"的节点，避开 flare1 这类
            带旋转/位移的部件，否则整机替换后模型会被那个矩阵搬走/转歪）。
"""
import json
import os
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


def _close(a, b, eps=1e-3):
    return all(abs(a[i] - b[i]) < eps for i in range(3))


def load_mesh(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return (d["vertices"], d["normals"], d["uvs"], d["indices"])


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
        print("用法: python wtmesh.py 模型.grp 网格.json 输出.grp [模型资源名] [--node 节点名,...]")
        sys.exit(1)
    grp, mesh, out = sys.argv[1], sys.argv[2], sys.argv[3]
    only = None
    nodes = None
    i = 4
    while i < len(sys.argv):
        a = sys.argv[i]
        if a == "--res" and i + 1 < len(sys.argv):
            only = sys.argv[i + 1]
            i += 2
        elif a == "--node" and i + 1 < len(sys.argv):
            nodes = sys.argv[i + 1].split(",")
            i += 2
        elif only is None and not a.startswith("--"):
            only = a  # 兼容旧用法：第 4 个位置参数 = 资源名
            i += 1
        else:
            i += 1
    mesh = load_mesh(mesh)
    if nodes:
        print("指定节点:", nodes)
    done = apply_mesh_to_grp(grp, mesh, out, only, nodes)
    print("已写模型资源:", done)
