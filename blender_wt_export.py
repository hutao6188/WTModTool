# -*- coding: utf-8 -*-
"""WT 模型导出（Blender 插件）。

安装：Blender → 编辑 → 偏好设置 → 插件 → 安装 → 选本文件 → 勾选。
用法：选中要导出的网格 → 3D 视图侧栏「WT」标签 → 点「导出 WT 模型」。
输出：JSON（顶点/法线/UV/三角形），交给 WTModTool 的 wtmesh.py 生成 .grp。

坐标：Blender(Z 上) → 游戏(默认 X 右 / Y 前 / Z 上，可改 CONVERT)。
"""
import bpy
import json
import os
from mathutils import Vector

bl_info = {
    "name": "WT 模型导出",
    "author": "WTModTool",
    "version": (1, 0),
    "blender": (3, 0, 0),
    "location": "3D 视图侧栏 → WT",
    "description": "把选中网格导出成 WTModTool 可用的 JSON（顶点/法线/UV/索引）",
}

# Blender(x,y,z) → 游戏(x,y,z)。默认：X→X，Z→Y(前)，-Y→Z
CONVERT = ((1, 0, 0), (0, 0, 1), (0, -1, 0))


def _conv(v):
    return [sum(v[i] * CONVERT[j][i] for i in range(3)) for j in range(3)]


class WT_OT_export_model(bpy.types.Operator):
    bl_idname = "wt.export_model"
    bl_label = "导出 WT 模型"
    bl_options = {"REGISTER"}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH", default="//wt_model.json")

    def execute(self, context):
        objs = [o for o in context.selected_objects if o.type == "MESH"]
        if not objs:
            self.report({"ERROR"}, "先选中一个网格")
            return {"CANCELLED"}
        verts, normals, uvs, indices = [], [], [], []
        deps = context.evaluated_depsgraph_get()
        for ob in objs:
            ev = ob.evaluated_get(deps)
            me = ev.to_mesh()
            try:
                me.calc_normals_split()
            except Exception:
                pass
            uvlay = me.uv_layers.active
            mw = ob.matrix_world
            tris = [t for t in me.loop_triangles]
            if not tris:
                me.calc_loop_triangles()
                tris = list(me.loop_triangles)
            for lt in tris:
                for li in lt.loops:
                    lp = me.loops[li]
                    verts.append(_conv(list(mw @ me.vertices[lp.vertex_index].co)))
                    n = lp.normal if hasattr(lp, "normal") else Vector((0, 0, 1))
                    normals.append(_conv(list(n)))
                    uvs.append(list(uvlay.data[li].uv) if uvlay else [0.0, 0.0])
                    indices.append(len(verts) - 1)
            ev.to_mesh_clear()
        path = bpy.path.abspath(self.filepath)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f)
        self.report({"INFO"}, "已导出 %s（顶点 %d）" % (path, len(verts)))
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
    bpy.utils.unregister_class(WT_OT_export_model)
    bpy.utils.unregister_class(WT_PT_panel)


if __name__ == "__main__":
    register()
