# -*- coding: utf-8 -*-
"""WT 模型导出（Blender 插件）。

安装：Blender → 编辑 → 偏好设置 → 插件 → 从磁盘安装 → 选本文件 → 勾选。
用法：选中要导出的网格 → 3D 视图侧栏「WT」标签 → 点「导出 WT 模型」。
输出：JSON（vertices / normals / uvs / indices），交给 WTModTool 的 wtmesh.py 生成 .grp。

坐标系（实测 A5M4 原始模型得出，见 _verify/ 下的验证脚本）：
    Blender  机头 +Y，上方 +Z，右手 +X
    游戏     机头 +X，上方 +Z，左侧 +Y   ← rigid 部件的顶点空间
    即 game = (blender_y, -blender_x, blender_z)，行列式 +1（不会镜像、法线不用翻）

历史：v1.0 的 CONVERT 是 (x, z, -y)，会把机头打到"下方"，且 execute() 里少了组装
输出字典的那一步，导出直接 NameError。v1.1 已修正，并在 Blender 5.3 无头模式实测通过。
"""
import json
import os

import bpy
from mathutils import Vector

bl_info = {
    "name": "WT 模型导出",
    "author": "WTModTool",
    "version": (1, 1),
    "blender": (3, 0, 0),
    "location": "3D 视图侧栏 → WT",
    "description": "把选中网格导出成 WTModTool 可用的 JSON（顶点/法线/UV/索引）",
    "category": "Import-Export",
}

# Blender(x,y,z) → 游戏局部(x,y,z)。机头 +Y→+X，上 +Z→+Z，右手 +X→-Y（+Y 是左侧）
CONVERT = ((0, 1, 0), (-1, 0, 0), (0, 0, 1))


def _conv(v):
    """用 CONVERT 变换一个 3 维向量（点、法线同一套，因为 CONVERT 是纯旋转）。"""
    return [v[0] * CONVERT[j][0] + v[1] * CONVERT[j][1] + v[2] * CONVERT[j][2]
            for j in range(3)]


def _loop_normals(me):
    """取每圈法线：5.x/4.1+ 用 corner_normals，老版本退回 loops[].normal。"""
    try:
        cn = me.corner_normals
        if len(cn) == len(me.loops):
            return [cn[i].vector for i in range(len(cn))]
    except Exception:
        pass
    try:
        return [lp.normal for lp in me.loops]
    except Exception:
        return [Vector((0.0, 0.0, 1.0)) for _ in me.loops]


def _collect(objs, context, dedupe=True):
    """把选中网格炸成三角形汤；按 (顶点, 法线, UV) 去重减少顶点数。"""
    verts, normals, uvs, indices = [], [], [], []
    lookup = {}
    deps = context.evaluated_depsgraph_get()
    total_tris = 0
    for ob in objs:
        ev = ob.evaluated_get(deps)
        try:
            me = ev.to_mesh()
        except Exception:
            me = None
        if me is None:
            continue
        try:
            me.calc_loop_triangles()
            tris = list(me.loop_triangles)
            total_tris += len(tris)
            if not tris:
                continue
            lg = _loop_normals(me)
            uvlay = me.uv_layers.active
            mw = ob.matrix_world
            # 法线用逆转置，非等比缩放才不会把法线拉歪
            nm = mw.to_3x3().inverted_safe().transposed()
            # 世界坐标一次算好
            wco = [mw @ v.co for v in me.vertices]
            wn = [(nm @ Vector(n)).normalized() for n in lg]
            for lt in tris:
                for li in lt.loops:
                    lp = me.loops[li]
                    vi = lp.vertex_index
                    p = _conv(list(wco[vi]))
                    n = _conv(list(wn[li]))
                    uv = list(uvlay.data[li].uv) if uvlay else [0.0, 0.0]
                    if dedupe:
                        key = (vi,
                               round(n[0], 4), round(n[1], 4), round(n[2], 4),
                               round(uv[0], 5), round(uv[1], 5))
                        got = lookup.get(key)
                        if got is None:
                            got = len(verts)
                            lookup[key] = got
                            verts.append(p)
                            normals.append(n)
                            uvs.append(uv)
                        indices.append(got)
                    else:
                        indices.append(len(verts))
                        verts.append(p)
                        normals.append(n)
                        uvs.append(uv)
        finally:
            try:
                ev.to_mesh_clear()
            except Exception:
                pass
    return {"vertices": verts, "normals": normals, "uvs": uvs,
            "indices": indices}, total_tris


class WT_OT_export_model(bpy.types.Operator):
    bl_idname = "wt.export_model"
    bl_label = "导出 WT 模型"
    bl_description = "把选中网格导出成 WTModTool 能用的 JSON"
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH", default="//wt_model.json")
    dedupe: bpy.props.BoolProperty(
        name="合并重复顶点", default=True,
        description="按 顶点/法线/UV 合并，减少顶点数（面数大的模型建议开）")

    def execute(self, context):
        objs = [o for o in context.selected_objects if o.type == "MESH"]
        if not objs:
            self.report({"ERROR"}, "先选中要导出的网格")
            return {"CANCELLED"}
        data, total_tris = _collect(objs, context, self.dedupe)
        if not data["indices"]:
            self.report({"ERROR"}, "选中对象里没有三角形（是不是没建面？）")
            return {"CANCELLED"}
        data["meta"] = {
            "generator": "WTModTool blender_wt_export %d.%d" % bl_info["version"],
            "blender": bpy.app.version_string,
            "axis": "game = (blender_y, -blender_x, blender_z)",
            "objects": [o.name for o in objs],
            "triangles": total_tris,
            "vertices": len(data["vertices"]),
        }
        path = bpy.path.abspath(self.filepath)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
        self.report({"INFO"}, "已导出 %s（三角形 %d / 顶点 %d）" % (
            path, total_tris, len(data["vertices"])))
        return {"FINISHED"}

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}


class WT_PT_panel(bpy.types.Panel):
    bl_label = "WT 模型导出"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "WT"

    def draw(self, context):
        col = self.layout.column()
        col.operator("wt.export_model", text="导出 WT 模型")


def register():
    bpy.utils.register_class(WT_OT_export_model)
    bpy.utils.register_class(WT_PT_panel)


def unregister():
    bpy.utils.unregister_class(WT_PT_panel)
    bpy.utils.unregister_class(WT_OT_export_model)


if __name__ == "__main__":
    register()
