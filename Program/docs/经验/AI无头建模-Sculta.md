# AI 无头建模：Sculta（替代 Blender 的 AI 建模前端）+ wtmesh 桥接

> 2026-12-15 · 参考项目：<https://github.com/wrong-nebula/sculta>（GPL-3.0，v0.4.7）
> 配套：`Program/tools/sculta_setup.py`（按需下载）、`Program/wtmesh.py`（新增 `.obj/.glb/.stl` 入口）
> 测试：`fix297/t_sculta.py`（离线，ALL PASS）；示例：`Program/work/sculta/test_tank.sculta`

## 0. 结论（TL;DR）

- **Sculta 适合当我们的「AI 无头建模前端」**：单个 ~4.7MB 的 Windows exe（另有 npm WASM / MCP server），
  用声明式 `Sculta-Pipe`（`box | bevel | cut | add | align | unwrap …`）无头建模，导出 `.obj/.glb/.stl`；
  不用装 953MB 的 Blender、不用 `bpy` 脚本，AI 直接写文本就能建/改模型。
- **链路已打通并实测**：`Sculta-Pipe → 模型.glb/.obj → wtmesh.py → 载具 .grp`（整机替换）。
  `wtmesh.py` 现在同时支持旧的 Blender 插件 `.json` 和新的 `.obj/.glb/.stl`（向后兼容）。
- **不随发布包分发**：Sculta 是 GPL-3.0，且只有 4MB；用 `python tools/sculta_setup.py` 按需下载到
  `work/sculta/bin/`（已做 SHA-256 校验）。`work/` 不进发布包。
- **适用边界**：本桥接是「单网格整机替换」——和现有 Blender 路线（`wtmesh.apply_mesh_to_grp` →
  `dynmodelwrite.replace_model_all`）同一套限制：每个 LOD 一个 elem 画新网格、可动节点/多部件
  （炮塔/起落架/螺旋桨动画）不保留；**没有**骨骼/蒙皮/动画/贴图绘制（这些仍用 Blender 或其它工具）。

## 1. Sculta 是什么（速览）

| 项 | 值 |
|---|---|
| 形态 | 纯 Rust 无头 3D 建模引擎：`sculta`（CLI，~1.7MB）/ `sculta-mcp`（MCP server）/ WASM（~0.8MB，npm `sculta-3d`） |
| 语言 | `Sculta-Pipe`（默认）：`name = box(...) | bevel(...) | cut(...) | add(...) | align(...) | unwrap()`；语义选择器（`top_rim`/`outer_rim`/`sides`…，不用顶点索引） |
| 能力 | 图元（box/cyl/cone/sphere/torus/pipe/revolve/extrude2d/loft/gear/thread/text3d…）、布尔（严格水密）、bevel/shell/subsurf、镜像/阵列、`clearance`/`section`/`features` 查询、`lint`/`--critique` |
| 导出 | `.glb`（Y-up，含法线/UV）、`.obj`、`.stl`、`.3mf`、`.step`（B-Rep）、`.svg` 蓝图、`.png` 4 视图渲染（零 GPU）、`.blend`（需本地 Blender） |
| 导入 | `.glb` / `.obj` / `.stl`（`load("x.glb")`）、`decimate()` 减面、`unwrap()` 生成 LSCM UV |
| AI 集成 | CLI、MCP（4 个工具：`eval`/`inspect`/`tx`/`export`，schema ~900 token）、`SKILL.md`/`AGENTS.md`/`llms.txt`、GF(?) 语法 |
| 许可 | GPL-3.0-or-later |

> 它的定位是「Blender 的 headless 建模/布尔/预览子集」：面向程序化硬表面建模，**不是** DCC 替代
> （不做雕刻/绑定/动画/贴图绘制）。对我们要的「AI 写文本造一个整机/单网格模型 → 进游戏」正好对口。
> （Sculta README 里有 vs Blender 的 benchmark：冷启动 15ms、token 少 3.5× 等；本机只验证链路，不背书数字。）

## 2. 安装（按需，不随包）

```powershell
# 在 Program 目录下（默认 v0.4.7；--force 重下；--mcp 额外打印 MCP 配置片段）
F:\warrr\WarThunderOffline_0.9.5\WarThunderOffline\WarThunderOffline\runtime\python\python.exe tools\sculta_setup.py
# → work\sculta\bin\sculta.exe / sculta-mcp.exe（已按 GitHub Release 的 .sha256 校验）
work\sculta\bin\sculta.exe --version   # sculta 0.4.7
```

- 手动：GitHub Releases 下载 `sculta-windows-x86_64.zip`（~4MB）解压即可；其它平台有 linux/macOS 包。
- npm/WASM：`npx -y sculta-3d eval --strict --out x.glb x.sculta`（需要 Node/npm；本机只有 node 没有 npm，故用原生 exe）。
- 接 AI 客户端（可选）：`sculta-mcp.exe` 当 MCP server（配置片段见 `tools/sculta_setup.py --mcp` 输出）：
  `{"mcpServers":{"sculta":{"command":"<...>\\work\\sculta\\bin\\sculta-mcp.exe","args":[]}}}`。
  DSH 是否启用由 lead/用户决定（本机未改 DSH 配置）。

## 3. 最小工作流（已实测）

### 3.1 写模型（Sculta-Pipe）

`Program/work/sculta/test_tank.sculta`（示例：车体 2.4×4.0×1.0 米 + 圆柱炮塔 + 3 米炮管）：

```
# Z-up，单位米；约定：+Y=车头/前、+X=右、+Z=上
hull   = box(2.4, 4.0, 1.0) | bevel("all", 0.08) | align(z, min, 0)
turret = cyl(0.9, 0.7) | bevel("top", 0.05) | align(z, min, 1.0)
barrel = cyl(0.09, 3.0) | rot(90, 0, 0) | align(y, max, 4.6) | align(z, center, 1.35)
tank   = hull | add(turret) | add(barrel)        # 最后一行=要导出的 part（默认只导出最后/最后改的 part）
```

要看预览/蓝图（可选；零 GPU，几毫秒）：

```powershell
work\sculta\bin\sculta.exe eval --strict --out test_tank.png --draw test_tank.svg test_tank.sculta
```

### 3.2 导出 + 写回游戏模型

```powershell
# 1) 导出（要贴图/UV 时：在最后那个 part 末尾加 | unwrap()，并导出 .glb；只测形状用 .obj 即可）
work\sculta\bin\sculta.exe eval --strict --out tank.glb tank.sculta
work\sculta\bin\sculta.exe eval --strict --out tank.obj tank.sculta

# 2) 写进载具 .grp（整机替换；输出到新文件，不改原包）
python wtmesh.py 原模型.grp tank.glb 新模型.grp [--node fuse] [--flip-v] [--space as-is] [--scale 1.0]
```

- `.glb`：法线/UV 都带（`unwrap()` 后 glTF 带 `TEXCOORD_0`/`NORMAL`/`TANGENT`）；**推荐**。
- `.obj`：Sculta 的 OBJ 只写 `v`/`f`（无法线/UV）→ 桥接按 35° 折痕角重算法线、UV 填 (0,0)（无贴图/纯色可用）。
- `.stl`：也能用（按 Z-up 映射、35° 重算法线、UV=0）。
- `.json`：旧的 Blender 插件格式（`blender_wt_export.py` 导出；已是游戏空间）——原样兼容、不旋转。
- 之后：用工具 3D 视图或进游戏验证新 `.grp`（装回游戏用现有的换模型资源/新载具流程，见 `指引.md` §9 / `新载具开发手册.md`）。

### 3.3 坐标/单位约定（重要）

- **Sculta 约定（建模时请照这个摆）**：内部 Z-up 右手系，**+Y=车头/前、+X=右、+Z=上**，默认单位=米（与游戏一致）。
- **游戏模型局部空间**（实测 a5m4 `fuse/wing/tail` 节点）：**X=前、Y=左、Z=上**。
- 桥接自动做的旋转（纯旋转 det=+1，不镜像/不翻法线）：
  - `.obj/.stl`（Sculta Z-up）：`(x, y, z) → (y, -x, z)`
  - `.glb`（glTF Y-up；Sculta 导出时 `[x, z, -y]`）：`(gx, gy, gz) → (-gz, -gx, gy)`
  - `--space as-is`：不旋转（网格已经是游戏局部空间）；`--scale`：统一缩放。
  - 与 `blender_wt_export.py` 的 `CONVERT`（`game = (blender_y, -blender_x, blender_z)`）一致，所以 Blender 里
    「机头 +Y」和 Sculta 里「+Y 车头」是同一个约定。
- `--flip-v`：贴图上下颠倒时再开（OBJ 无 UV 不受影响；glb 的 v 与 Blender/游戏 UV 的 v 方向若反了用它）。

## 4. wtmesh.py 桥接实现要点（代码在哪）

- `wtmesh.load_mesh(path, space=None, scale=1.0, flip_v=False)`：
  - 按扩展名分派：`.json`→旧格式（不旋转）；`.obj` / `.glb` / `.stl`→解析后统一成
    `(vertices, normals, uvs, indices)`，再走原来的 `apply_mesh_to_grp` → `dynmodelwrite.replace_model_all`。
- OBJ：`v/vt/vn/f`；n 边形按扇形三角化；有 `vn` 用 `vn`，否则 35° 折痕平滑重算法线（面积加权）；
  按 `(位置, 法线, UV)` 去重（与 Blender 插件同一去重口径）。
- GLB（纯标准库，无依赖）：解析 JSON/BIN chunk；accessor/bufferView 读取（float32 及整数索引）；
  遍历 scene→节点树、合成 TRS/matrix；多 mesh/多 primitive 合并；法线做逆转置；缺 NORMAL 时重算；
  `TEXCOORD_0` 缺失→(0,0)；`EXT_mesh_gpu_instancing` 只取首个实例（stderr 警告）；非三角形 primitive 跳过（警告）。
- STL：二进制/ASCII；焊接同位置顶点后 35° 折痕平滑。
- 测试：`fix297/t_sculta.py`（ALL PASS）：
  - OBJ 映射（bbox `[-2,-1.2,0]..[4.6,1.2,1.7]`，即 X=sculta Y）、法线单位化、UV=0、三角化 360；
  - GLB 映射（`[-2,-1.2,0]..[2,1.2,1.7]`）、带 UV、法线单位化；
  - 写进 **`a5m.grp` 副本**：`a5m4@fuse` & `a5m4_cockpit@fuse` 两个模型资源都被替换，
    `dynmodel.parse` 后 `buffer0.vertex_count` = 新网格顶点数（OBJ 416 / GLB 232），
    解码前 60 顶点落在期望包围盒内，二次写回/再解析 OK；STL 同样 OK；
  - 旧 `.json` 入口回归：不旋转、4 顶点/2 三角 → `a5m.grp` `buffer0=4`；
  - `--space as-is`、`--scale 2.0` 行为正确。
- 复现：`F:\...\python.exe -X utf8 fix297\t_sculta.py`（`fix297` 在 `E:\DSH\team\work\wtmodtool\`；测试文件都写
  `Program/work/sculta/out/`，不碰游戏目录）。

## 5. 已知限制 / 注意

1. **整机替换 = 单网格**：`replace_model_all` 把每个 LOD 的「一个 elem」改成画整份新网格、其余 elem 清零。
   适合「车/炮/飞机整机外形」；**可动部件（炮塔旋转、起落架、螺旋桨）不会单独动**，多节点/多材质分区
   不会保留（和既有 Blender 路线完全相同的限制）。要做可动分件需按节点/资源逐个写（未做）。
2. **材质/贴图**：桥接只写几何（位置/法线/UV）；材质槽/贴图仍归 `.grp` 原材质/`dxp.bin` 管。
   Sculta `unwrap()` 给 LSCM UV；贴图本身要 dds → `dxp.bin`（现有换贴图流程）。
3. **Sculta OBJ 不写 `vt/vn`**：要 UV/法线请导出 `.glb`（或让桥接 35° 重算）。
4. **sculta 默认只导出「最后/最后修改的 part」**：把要进游戏的合成体放最后一行（或 `--scene` 导出全部，
   桥接会把多个节点/primitive 合并成一个网格）。
5. **受游戏格式约束**：顶点量化 `SHORT4N`（按包围盒重算 offset/scale）、LOD/elem 由 `replace_model_all`
   处理；细节见 `指引.md` §9.6–9.9 与 `新载具开发手册.md`。
6. **许可**：Sculta 是 GPL-3.0-or-later；本仓库**不打包**它的二进制/代码，仅提供 `sculta_setup.py` 按需下载 +
   CLI 调用（聚合而非链接）。若要把 sculta 放进发布包/二次分发，需附 GPL 许可与源码获取方式。
7. **本机环境**：只有 `node.exe` 没有 `npm/npx` → 用 Windows 原生 exe；GitHub 下载走 python `urllib`
   （`git push` 网络在本机时常失败，但 release 下载可通）。

## 6. 与 Blender 路线怎么选

| 场景 | 建议 |
|---|---|
| AI 智能体/脚本写文本造一个整机或单网格模型、快速迭代外形 | **Sculta**（写 `.sculta` 文本 → `eval` → `.glb` → `wtmesh.py`），几十毫秒一轮，不占内存 |
| 需要骨骼/蒙皮/动画/雕刻/贴图绘制/复杂材质烘焙 | **Blender**（Sculta 明确不覆盖这些） |
| 只是换现有模型的网格/贴图/损伤态 | 现有流程（`wtmesh.py` 换网格；`grpwrite.py`/换贴图） |
| 需要 png 预览/蓝图给文档或 AI 自检 | Sculta 自带 `--render`/`--draw`（零 GPU，SVG 带尺寸标注） |

## 7. 下一步可做（按价值排序）

1. **多部件/多节点写入**：按节点名（炮塔/炮管/起落架/螺旋桨）分别写子网格，保留可动件——需要扩展
   `replace_model_all`（按 elem/node 对应）并让 Sculta `--scene` 的 `group()`/`inst()` 名字映射到节点。
2. **AI 建模工作流**：DSH 里接 `sculta-mcp.exe`（MCP）或直接 CLI；把「写 .sculta → `--render` 预览 →
   `wtmesh` → 3D 视图自检」做成固定步骤 / 模板（参考 `work/sculta/test_tank.sculta`）。
3. **贴图管线**：Sculta `unwrap()` + 外部绘制/生成贴图 → dds → `dxp.bin`；验证 UV `--flip-v` 取向。
4. **自检**：`sculta lint --critique`（水密/接触图/壁厚）+ `wtmesh` 解析回读已够用；可加「换完模型后用
   工具 3D 视图自动截一帧」的回归。

## 8. 参考

- 仓库：<https://github.com/wrong-nebula/sculta>（README、`docs/reference/language-and-formats.md`、`docs/reference/cli.md`、`AGENTS.md`）
- Release：<https://github.com/wrong-nebula/sculta/releases/latest>（`sculta-windows-x86_64.zip`、`.sha256`）
- 本地文档副本：`E:\DSH\team\work\wtmodtool\fix297\sculta_docs\`
- 相关：`指引.md` §9.6–9.9、`新载具开发手册.md` §1.4、`知识库.md` §89、`fix297/REPORT.md`
