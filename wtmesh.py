# -*- coding: utf-8 -*-
"""把 Blender 导出的网格 JSON 写进载具 .grp。

配套：blender_wt_export.py（Blender 侧导出 JSON）。

用法：
    python wtmesh.py 模型.grp 网格.json 输出.grp [模型资源名]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dynmodelwrite as DW
import grpwrite as GW

MODEL_CLASS = 0xB4B7D9C4


def load_mesh(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    return (d["vertices"], d["normals"], d["uvs"], d["indices"])


def apply_mesh_to_grp(grp_path, mesh, out_path, only_resource=None):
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
            e["data"] = DW.replace_model_all(e["data"], verts, normals, uvs, indices, 0)
            done.append(e["name"])
        except Exception as ex:
            done.append("%s(失败:%s)" % (e["name"], ex))
    GW.write_grp(out_path, info["entries"], info["resData"], info["resDataNum"])
    return done


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("用法: python wtmesh.py 模型.grp 网格.json 输出.grp [模型资源名]")
        sys.exit(1)
    mesh = load_mesh(sys.argv[2])
    only = sys.argv[4] if len(sys.argv) > 4 else None
    done = apply_mesh_to_grp(sys.argv[1], mesh, sys.argv[3], only)
    print("已写模型资源:", done)
